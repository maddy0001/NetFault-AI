"""
engines/llm_rag_engine.py

LLM + RAG Integration for NetFaultAI — TANFINET BharatNet
==========================================================

This module enables conversational AI over the fault data using:
    - RAG (Retrieval-Augmented Generation): Embeds network docs, syslog history,
      and fault patterns into a vector store for grounded Q&A
    - LLM: Generates natural-language explanations, summaries, and recommendations

ARCHITECTURE:
    ┌─────────────────────────────────────────────────────────────┐
    │                    LLM + RAG PIPELINE                       │
    │                                                             │
    │  [Fault Verdict]──┐                                         │
    │  [SNMP Metrics]───┤──► Prompt Builder ──► LLM API ──► Answer│
    │  [Syslog Evidence]┤         ▲                               │
    │  [Ticket Data]────┘         │                               │
    │                        RAG Context                          │
    │                   ┌────────┴────────┐                       │
    │                   │ Vector Store    │                       │
    │                   │ - BharatNet RFP │                       │
    │                   │ - OSI playbooks │                       │
    │                   │ - GPON specs    │                       │
    │                   │ - Past tickets  │                       │
    │                   └─────────────────┘                       │
    └─────────────────────────────────────────────────────────────┘

HOW TO INTEGRATE — 3 OPTIONS:
    Option A: Anthropic Claude API (claude-sonnet-4-20250514) — RECOMMENDED
    Option B: OpenAI GPT-4o API
    Option C: Local model via Ollama (llama3, mistral) — fully offline

USAGE:
    from engines.llm_rag_engine import LLMRAGEngine

    engine = LLMRAGEngine(provider="claude")  # or "openai" / "ollama"
    answer = engine.explain_fault(verdict)
    answer = engine.chat(question="Why did BGP go down?", verdict=verdict)
    answer = engine.generate_rca_report(verdict)
"""

import os
import json
from typing import Optional


# ═══════════════════════════════════════════════════════════════════════════════
# KNOWLEDGE BASE — TANFINET DOCUMENTS FOR RAG
# ═══════════════════════════════════════════════════════════════════════════════

KNOWLEDGE_BASE = {
    "tanfinet_architecture": """
TANFINET BharatNet Phase-I Network Architecture:
- Customer ONT (Optical Network Terminal) at premises → LCO Fiber → OLT (Optical Line Terminal) at BHQ
- OLT connects to GP Ring (10 Gbps ring of 8-12 green switches)
- GP Ring connects to Block Ring (100 Gbps ring of blue routers)
- Block Ring connects to Aggregation Router
- Aggregation Router connects to MPLS CSC Lease BW clouds (multiple providers)
- MPLS CSC connects to S-NOC (State NOC) and Internet via Chennai & Trichy exit nodes
- Management: S-NOC monitors all nodes via SNMP, Syslog, NETCONF
- Scale: 48 Aggregation Blocks, 340 Block nodes, 12,525 GPs across Tamil Nadu
- Puducherry Phase-I: 1 SHQ, 2 DHQs, 4 OLTs (BHQs), 99 GPs = 106 nodes
""",

    "gpon_specs": """
GPON Technical Specifications (ITU-T G.984):
- Downstream: 2.488 Gbps, Upstream: 1.244 Gbps
- Maximum split ratio: 1:64 (typically 1:32 deployed)
- Maximum ODN reach: 20 km (Class B+: up to 28 dB loss budget)
- Tx power range (OLT): +2 to +7 dBm
- Rx sensitivity (OLT): -28 dBm minimum
- Healthy Tx (SFP at OLT port): -3 to -8 dBm
- DOM alarm thresholds: Tx < -15 dBm = degraded, < -20 dBm = failed
- LOS (Loss of Signal): Rx < -27 dBm or complete loss
- ONU/ONT registration: T-CONT, GEM port allocation
""",

    "fault_signatures": """
TANFINET Fault Signatures (from training data patterns):
1. Voltage Issue:     bandwidth_util=0%, CPU/Memory NORMAL, SNMP timeout
2. Hardware Defect:   packet_loss≈95%, latency>1500ms, DOM Tx<-20dBm
3. Traffic Congestion: bandwidth_util≈99%, CPU≈92%, packet_loss≈30%
4. Latency Degradation: latency 300-800ms, packet_loss 10-20%, BW partial
5. Connection Issue:  packet_loss≈90%, bandwidth=0%, BGP neighbor=Idle
6. Legacy Bottleneck: CPU≈99%, Memory≈97%, bandwidth_util LOW despite capacity
""",

    "osi_remediation": """
TANFINET OSI Remediation Quick Reference:
Layer 1 Physical faults → Field Engineer dispatch:
  - Power: Check UPS (48V DC), connect generator, replace battery
  - SFP: Read DOM, clean connector, replace module (match part number)
  - Fiber: OTDR from OLT, locate event, fusion splice, re-OTDR
  - Connection: Same as fiber + BGP reconvergence wait (2-3 min)

Layer 2 Data Link → NOC remote:
  - MAC overflow: clear mac-address-table dynamic, reduce aging timer
  - STP storm: identify TC source, disable port briefly, re-enable

Layer 3 Network → NOC remote:
  - Congestion: adjust QoS policy-map, increase CIR, apply WRED
  - BGP: verify neighbor config, check AS numbers, clear soft-in
""",

    "bharatnet_sla": """
BharatNet Phase-I SLA Requirements:
- Network availability: 99.5% per month (≈ 3.6 hours downtime allowed)
- Mean Time to Repair (MTTR): 4 hours for physical faults
- Fault detection: within 15 minutes via SNMP/Syslog
- Ticket response: NOC acknowledgement within 5 minutes
- Field dispatch: within 30 minutes of CRITICAL ticket creation
- Fiber cut restoration: 6 hours (with fusion splice equipment)
- SLA breach penalty: per RFP contract terms
""",
}


# ═══════════════════════════════════════════════════════════════════════════════
# PROMPT BUILDER
# ═══════════════════════════════════════════════════════════════════════════════

class PromptBuilder:
    """
    Builds structured prompts combining:
    - Fault verdict data (structured JSON)
    - RAG context (relevant knowledge base chunks)
    - User question
    """

    SYSTEM_PROMPT = """You are an expert NOC (Network Operations Center) engineer for TANFINET, 
the Tamil Nadu / Puducherry BharatNet Phase-I broadband network. 

You have deep expertise in:
- GPON/OLT technology (Nokia, Huawei, ZTE chassis)
- Cisco/Juniper routing (BGP, OSPF, MPLS)
- OSI layer troubleshooting (Layers 1-3 most common)
- BharatNet architecture (ONT → OLT → GP Ring → Block Ring → MPLS CSC)
- Network fault diagnosis from SNMP metrics and Syslog patterns

When answering:
- Be precise and technical — your audience is L2/L3 network engineers
- Reference specific hardware (OLT, ONT, SFP, OTDR, GP Ring switch)
- Give actionable CLI commands or field steps
- Cite OSI layers explicitly when explaining cascade failures
- Keep responses concise but complete
"""

    def build_fault_explanation_prompt(self, verdict: dict, rag_context: str) -> str:
        fn        = verdict.get("fault_node", "Unknown")
        ft        = verdict.get("fault_type", "Unknown")
        conf      = verdict.get("unified_confidence", 0)
        osi_l     = verdict.get("osi_layer", 1)
        osi_n     = verdict.get("osi_name", "Physical")
        blast     = verdict.get("blast_radius", {}).get("total_gps_affected", 0)
        ticket_t  = verdict.get("ticket", {}).get("type", "")
        syslog    = verdict.get("syslog_input", "")[:300]

        prompt = f"""
CURRENT FAULT DETECTED:
  Node:       {fn}
  Fault Type: {ft}
  Confidence: {conf:.0%}
  OSI Layer:  L{osi_l} ({osi_n})
  Impact:     {blast} ONTs/GPs offline
  Ticket:     {ticket_t}
  Syslog:     {syslog}

RELEVANT KNOWLEDGE:
{rag_context}

TASK: Provide a clear, technical explanation of:
1. What exactly failed and why (root cause at OSI L{osi_l})
2. How the failure cascades through the TANFINET architecture
3. Which customers are affected and how (ONT/GP/village level)
4. The top 3 immediate actions the NOC should take RIGHT NOW
5. One sentence on long-term prevention

Format your answer for a network engineer reading it in the NOC dashboard.
"""
        return prompt

    def build_chat_prompt(self, question: str, verdict: Optional[dict],
                          rag_context: str, chat_history: list) -> str:
        """Build a conversational prompt with history."""
        context_block = ""
        if verdict:
            context_block = (
                f"Active Fault: {verdict.get('fault_type')} at {verdict.get('fault_node')} "
                f"(L{verdict.get('osi_layer')} {verdict.get('osi_name')}, "
                f"{verdict.get('blast_radius',{}).get('total_gps_affected',0)} GPs affected)\n"
            )

        history_block = ""
        for msg in chat_history[-4:]:  # Last 4 turns
            role = "Engineer" if msg["role"] == "user" else "NOC AI"
            history_block += f"{role}: {msg['content']}\n"

        prompt = f"""
NETWORK CONTEXT:
{context_block}

RELEVANT KNOWLEDGE:
{rag_context}

CONVERSATION HISTORY:
{history_block}

Engineer: {question}
NOC AI:"""
        return prompt

    def build_rca_prompt(self, verdict: dict, rag_context: str) -> str:
        """Build a Root Cause Analysis report prompt."""
        return f"""
Generate a formal Root Cause Analysis (RCA) report for this TANFINET fault:

FAULT DATA:
{json.dumps({
    'fault_type': verdict.get('fault_type'),
    'fault_node': verdict.get('fault_node'),
    'osi_layer': verdict.get('osi_layer'),
    'confidence': f"{verdict.get('unified_confidence',0):.0%}",
    'gps_affected': verdict.get('blast_radius',{}).get('total_gps_affected',0),
    'ticket_type': verdict.get('ticket',{}).get('type'),
    'syslog': verdict.get('syslog_input','')[:200],
}, indent=2)}

KNOWLEDGE CONTEXT:
{rag_context}

Write a structured RCA with these sections:
1. INCIDENT SUMMARY (2 sentences)
2. ROOT CAUSE (technical, OSI-layer specific)
3. TIMELINE OF FAILURE (what happened in order)
4. CUSTOMER IMPACT (who affected, how many ONTs)
5. IMMEDIATE ACTIONS TAKEN
6. PREVENTIVE MEASURES (3 specific items)
7. RECOMMENDATION (hardware/config change)

Use professional NOC report language.
"""


# ═══════════════════════════════════════════════════════════════════════════════
# RAG RETRIEVER
# ═══════════════════════════════════════════════════════════════════════════════

class SimpleRAGRetriever:
    """
    Simple keyword-based RAG retriever using the built-in knowledge base.
    
    For production: replace with proper vector store (FAISS, ChromaDB, Pinecone)
    using sentence-transformers embeddings on:
        - BharatNet RFP documents
        - Historical ticket database (last 12 months)
        - GPON vendor manuals
        - OSI troubleshooting playbooks
        - SNMP MIB reference
    """

    def __init__(self):
        self.kb = KNOWLEDGE_BASE

    def retrieve(self, fault_type: str, osi_layer: int, question: str = "") -> str:
        """
        Retrieve relevant knowledge chunks for the given fault context.
        Returns concatenated context string for prompt injection.
        """
        chunks = []

        # Always include architecture context
        chunks.append(self.kb["tanfinet_architecture"])

        # Fault-specific knowledge
        chunks.append(self.kb["fault_signatures"])

        # Layer-specific remediation
        if osi_layer in (1, 2, 3):
            chunks.append(self.kb["osi_remediation"])

        # GPON specs for physical layer faults
        if osi_layer == 1:
            chunks.append(self.kb["gpon_specs"])

        # SLA for critical faults
        chunks.append(self.kb["bharatnet_sla"])

        return "\n---\n".join(chunks)

    # ── PRODUCTION UPGRADE PATH ───────────────────────────────────────────────
    # To upgrade to proper RAG with vector search:
    #
    # from sentence_transformers import SentenceTransformer
    # import faiss
    # import numpy as np
    #
    # class FAISSRetriever:
    #     def __init__(self, docs_dir="data/knowledge_base/"):
    #         self.model = SentenceTransformer('all-MiniLM-L6-v2')  # 384-dim
    #         self.index, self.texts = self._build_index(docs_dir)
    #
    #     def _build_index(self, docs_dir):
    #         texts = load_all_documents(docs_dir)  # Load PDFs, MDs, CSVs
    #         embeddings = self.model.encode(texts)
    #         index = faiss.IndexFlatL2(384)
    #         index.add(np.array(embeddings))
    #         return index, texts
    #
    #     def retrieve(self, query, top_k=5):
    #         q_emb = self.model.encode([query])
    #         distances, indices = self.index.search(q_emb, top_k)
    #         return "\n---\n".join([self.texts[i] for i in indices[0]])


# ═══════════════════════════════════════════════════════════════════════════════
# LLM PROVIDERS
# ═══════════════════════════════════════════════════════════════════════════════

def _call_claude(prompt: str, system: str, api_key: str) -> str:
    """Call Anthropic Claude API (claude-sonnet-4-20250514)."""
    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            system=system,
            messages=[{"role": "user", "content": prompt}]
        )
        return message.content[0].text
    except ImportError:
        return "Install Anthropic SDK: pip install anthropic"
    except Exception as e:
        return f"Claude API error: {e}"


def _call_openai(prompt: str, system: str, api_key: str) -> str:
    """Call OpenAI GPT-4o API."""
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": prompt},
            ],
            max_tokens=1024,
        )
        return response.choices[0].message.content
    except ImportError:
        return "Install OpenAI SDK: pip install openai"
    except Exception as e:
        return f"OpenAI API error: {e}"


def _call_ollama(prompt: str, system: str, model: str = "llama3") -> str:
    """Call local Ollama model (fully offline — no API key needed)."""
    try:
        import requests
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": model,
                "prompt": f"{system}\n\n{prompt}",
                "stream": False,
            },
            timeout=60,
        )
        return response.json().get("response", "No response from Ollama")
    except Exception as e:
        return (f"Ollama error: {e}\n"
                f"Start Ollama with: ollama serve && ollama pull {model}")


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN ENGINE CLASS
# ═══════════════════════════════════════════════════════════════════════════════

class LLMRAGEngine:
    """
    LLM + RAG engine for NetFaultAI.
    
    Provides natural-language explanations, RCA reports, and chat Q&A
    grounded in TANFINET-specific knowledge.

    Args:
        provider : 'claude' | 'openai' | 'ollama'
        api_key  : API key (not needed for Ollama)
        model    : Override default model name
    """

    def __init__(self, provider: str = "claude", api_key: str = "", model: str = ""):
        self.provider  = provider
        self.api_key   = api_key or os.environ.get("ANTHROPIC_API_KEY", "") or \
                         os.environ.get("OPENAI_API_KEY", "")
        self.model     = model
        self.retriever = SimpleRAGRetriever()
        self.builder   = PromptBuilder()
        self.chat_history: list = []

    def _call_llm(self, prompt: str) -> str:
        """Route to correct LLM provider."""
        system = self.builder.SYSTEM_PROMPT
        if self.provider == "claude":
            return _call_claude(prompt, system, self.api_key)
        elif self.provider == "openai":
            return _call_openai(prompt, system, self.api_key)
        elif self.provider == "ollama":
            return _call_ollama(prompt, system, self.model or "llama3")
        else:
            return f"Unknown provider: {self.provider}. Use 'claude', 'openai', or 'ollama'."

    def explain_fault(self, verdict: dict) -> str:
        """
        Generate a technical explanation of the active fault.
        Used in the NOC dashboard 'AI Explain' button.
        """
        rag = self.retriever.retrieve(
            fault_type=verdict.get("fault_type", ""),
            osi_layer=verdict.get("osi_layer", 1),
        )
        prompt = self.builder.build_fault_explanation_prompt(verdict, rag)
        return self._call_llm(prompt)

    def chat(self, question: str, verdict: Optional[dict] = None) -> str:
        """
        Conversational Q&A with the NOC AI.
        Maintains conversation history for context.
        """
        rag = self.retriever.retrieve(
            fault_type=verdict.get("fault_type", "") if verdict else "",
            osi_layer=verdict.get("osi_layer", 1)    if verdict else 1,
            question=question,
        )
        prompt = self.builder.build_chat_prompt(
            question=question,
            verdict=verdict,
            rag_context=rag,
            chat_history=self.chat_history,
        )
        answer = self._call_llm(prompt)

        # Store in history
        self.chat_history.append({"role": "user",      "content": question})
        self.chat_history.append({"role": "assistant",  "content": answer})

        return answer

    def generate_rca_report(self, verdict: dict) -> str:
        """
        Generate a formal Root Cause Analysis report.
        Suitable for management review and SLA documentation.
        """
        rag = self.retriever.retrieve(
            fault_type=verdict.get("fault_type", ""),
            osi_layer=verdict.get("osi_layer", 1),
        )
        prompt = self.builder.build_rca_prompt(verdict, rag)
        return self._call_llm(prompt)

    def clear_history(self):
        """Clear conversation history."""
        self.chat_history = []


# ═══════════════════════════════════════════════════════════════════════════════
# STREAMLIT WIDGET — Add this to your dashboard pages
# ═══════════════════════════════════════════════════════════════════════════════

def render_llm_chat_widget(verdict: Optional[dict], provider: str = "claude"):
    """
    Ready-to-use Streamlit widget for NOC AI chat.
    
    Add to either dashboard page:
        from engines.llm_rag_engine import render_llm_chat_widget
        render_llm_chat_widget(verdict=st.session_state.verdict)
    """
    import streamlit as st

    st.markdown("---")
    st.markdown("#### 🤖 NOC AI Assistant — Ask Anything")

    # API key input (only needed for Claude/OpenAI)
    if provider in ("claude", "openai"):
        env_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not env_key:
            api_key = st.text_input(
                "API Key",
                type="password",
                placeholder="sk-... or anthropic key",
                help="Set ANTHROPIC_API_KEY or OPENAI_API_KEY environment variable to avoid re-entering",
            )
        else:
            api_key = env_key
            st.caption(f"✓ API key loaded from environment ({provider})")
    else:
        api_key = ""
        st.caption("🦙 Using local Ollama model (no API key required)")

    # Initialize engine in session state
    if "llm_engine" not in st.session_state:
        st.session_state.llm_engine = LLMRAGEngine(provider=provider, api_key=api_key)

    if "llm_messages" not in st.session_state:
        st.session_state.llm_messages = []

    # Chat display
    for msg in st.session_state.llm_messages:
        role_icon = "👤" if msg["role"] == "user" else "🤖"
        st.markdown(
            f'<div style="font-family:Inter,sans-serif;padding:8px 12px;margin:4px 0;'
            f'border-radius:8px;background:{"#0F1628" if msg["role"]=="user" else "#050B18"};'
            f'border-left:3px solid {"#2563EB" if msg["role"]=="user" else "#7C3AED"};">'
            f'{role_icon} {msg["content"]}'
            f'</div>',
            unsafe_allow_html=True
        )

    # Quick action buttons
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("💡 Explain Fault", use_container_width=True) and verdict:
            with st.spinner("Generating explanation…"):
                engine = st.session_state.llm_engine
                engine.api_key = api_key
                answer = engine.explain_fault(verdict)
                st.session_state.llm_messages.append(
                    {"role": "user", "content": "Explain the current fault"}
                )
                st.session_state.llm_messages.append(
                    {"role": "assistant", "content": answer}
                )
                st.rerun()

    with col2:
        if st.button("📄 Generate RCA", use_container_width=True) and verdict:
            with st.spinner("Writing RCA report…"):
                engine = st.session_state.llm_engine
                engine.api_key = api_key
                report = engine.generate_rca_report(verdict)
                st.session_state.llm_messages.append(
                    {"role": "user", "content": "Generate Root Cause Analysis report"}
                )
                st.session_state.llm_messages.append(
                    {"role": "assistant", "content": report}
                )
                st.rerun()

    with col3:
        if st.button("🧹 Clear Chat", use_container_width=True):
            st.session_state.llm_messages = []
            if "llm_engine" in st.session_state:
                st.session_state.llm_engine.clear_history()
            st.rerun()

    # Free-form question input
    user_q = st.text_input(
        "Ask the NOC AI",
        placeholder="Why did the BGP session drop? What tools do I need? How long will repair take?",
        key="llm_chat_input",
    )

    if user_q:
        with st.spinner("Thinking…"):
            engine = st.session_state.llm_engine
            engine.api_key = api_key
            answer = engine.chat(question=user_q, verdict=verdict)
            st.session_state.llm_messages.append({"role": "user",      "content": user_q})
            st.session_state.llm_messages.append({"role": "assistant",  "content": answer})
            st.rerun()


# ═══════════════════════════════════════════════════════════════════════════════
# INSTALLATION GUIDE
# ═══════════════════════════════════════════════════════════════════════════════

INSTALLATION_GUIDE = """
LLM + RAG Integration — Installation Guide
==========================================

OPTION A: Anthropic Claude (RECOMMENDED — best for technical NOC use)
-----------------------------------------------------------------------
pip install anthropic

# Set API key:
export ANTHROPIC_API_KEY="your-key-here"

# In your dashboard:
from engines.llm_rag_engine import LLMRAGEngine, render_llm_chat_widget
render_llm_chat_widget(verdict=st.session_state.verdict, provider="claude")


OPTION B: OpenAI GPT-4o
------------------------
pip install openai

export OPENAI_API_KEY="sk-your-key-here"

# In your dashboard:
render_llm_chat_widget(verdict=st.session_state.verdict, provider="openai")


OPTION C: Local Ollama (fully offline — good for sensitive data)
----------------------------------------------------------------
# Install Ollama: https://ollama.ai
curl -fsSL https://ollama.ai/install.sh | sh
ollama pull llama3  # or mistral, gemma3
ollama serve        # in background

# In your dashboard:
render_llm_chat_widget(verdict=st.session_state.verdict, provider="ollama")


OPTION D: Production RAG with Vector Store
------------------------------------------
pip install sentence-transformers faiss-cpu chromadb

# Replace SimpleRAGRetriever with FAISSRetriever (see commented code in this file)
# Load these documents into the vector store:
#   data/knowledge_base/bharatnet_rfp.pdf
#   data/knowledge_base/gpon_specs.pdf
#   data/knowledge_base/osi_playbooks.md
#   data/knowledge_base/ticket_history.csv  ← last 12 months of real tickets


REQUIREMENTS TO ADD TO requirements.txt:
-----------------------------------------
# LLM (choose one)
anthropic>=0.34.0        # Option A
openai>=1.30.0           # Option B

# RAG (optional, for production)
sentence-transformers>=2.2.0
faiss-cpu>=1.7.4
chromadb>=0.4.0
"""


if __name__ == "__main__":
    print("NetFaultAI — LLM + RAG Engine")
    print("="*60)
    print(INSTALLATION_GUIDE)

    print("\nTesting SimpleRAGRetriever...")
    r = SimpleRAGRetriever()
    ctx = r.retrieve("Voltage Issue", 1)
    print(f"Retrieved {len(ctx)} characters of context for 'Voltage Issue L1'")

    print("\nTesting PromptBuilder...")
    pb = PromptBuilder()
    mock_verdict = {
        "fault_type": "Voltage Issue", "fault_node": "BHQ-KARAIKAL",
        "osi_layer": 1, "osi_name": "Physical",
        "unified_confidence": 0.96,
        "blast_radius": {"total_gps_affected": 28},
        "ticket": {"type": "field_dispatch"},
        "syslog_input": "%POWER-0-BATTERY_LOW: BHQ-KARAIKAL UPS critically low",
    }
    p = pb.build_fault_explanation_prompt(mock_verdict, ctx)
    print(f"Generated prompt: {len(p)} characters")

    print("\n✓ LLM+RAG engine ready")
    print("\nTo activate: add API key and call render_llm_chat_widget() in your dashboard")
    print("\nSee INSTALLATION_GUIDE above for setup instructions")
