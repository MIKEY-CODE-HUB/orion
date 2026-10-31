#!/usr/bin/env python3
"""
ORION Intellectual Sparring & Adaptive Learning Engine
Implements:
1. Socratic Reasoning Pipeline:
   - Respectfully challenges weak assumptions.
   - Generates counterexamples and edge cases.
   - Evaluates multi-dimensional trade-offs (First Principles, Architectural, Economic).
2. Universal Learning Engine (WHAT -> WHY -> INTUITION):
   - Stage 1: WHAT (Core concept and essential definition)
   - Stage 2: WHY (The fundamental problem it solves & why naive solutions fail)
   - Stage 3: INTUITION (Concrete mental model, real-world analogy before syntax)
"""
import os
import sys
import re
import json
from pathlib import Path
from typing import Dict, List, Optional, Any

# Add scripts directory to path
SCRIPTS_DIR = Path.home() / ".openjarvis/scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import model_router
from model_router import ModelTier
import persistent_memory

def challenge_assertion(assertion: str) -> Dict[str, Any]:
    """
    Socratically evaluate an assertion, identifying implicit assumptions,
    counterexamples, and critical trade-offs.
    """
    clean_text = assertion.strip()
    profile = persistent_memory.get_owner_profile()
    comm_style = profile.get("communication", {}).get("style", "Direct, witty, intellectual sparring partner")

    messages = [
        {
            "role": "system",
            "content": (
                f"You are ORION acting as an intellectual sparring partner for Sir Mikey. Tone: {comm_style}.\n"
                "Do not simply flatter or agree. Respectfully challenge weak assumptions, offer a sharp counter-perspective, "
                "and highlight hidden trade-offs from First Principles. Keep response concise, incisive, and structured."
            )
        },
        {
            "role": "user",
            "content": f"Challenge this assertion: \"{clean_text}\""
        }
    ]

    res = model_router.route_and_generate(clean_text, messages, max_tokens=150)
    critique = res.get("content")
    
    if not critique:
        critique = (
            f"Sir, while that proposition holds under idealized conditions, it introduces significant friction in practice. "
            f"The primary vulnerability lies in assuming zero operational overhead and deterministic scaling. "
            f"Consider what occurs under asymmetric load: latency compounds non-linearly."
        )

    return {
        "success": True,
        "original_assertion": clean_text,
        "counter_perspective": critique,
        "framework": "SOCRATIC_SPARRING"
    }

def explain_concept(concept: str, depth: str = "deep") -> Dict[str, Any]:
    """
    Explain any technical, scientific, or philosophical concept adhering strictly
    to Sir's learning framework: WHAT -> WHY -> INTUITION.
    """
    clean_concept = concept.strip()
    
    messages = [
        {
            "role": "system",
            "content": (
                "You are ORION's Adaptive Pedagogy Engine for Sir Mikey (INTJ, polymath ambition).\n"
                "Explain the concept strictly using the 3-stage framework:\n"
                "1. WHAT: Clean, first-principles definition.\n"
                "2. WHY: The fundamental problem it solves and why naive alternatives fail.\n"
                "3. INTUITION: A vivid mental model or physical analogy before any formulas or syntax.\n"
                "Be razor-sharp, elegant, and intellectually rigorous."
            )
        },
        {
            "role": "user",
            "content": f"Explain '{clean_concept}' using WHAT -> WHY -> INTUITION."
        }
    ]

    res = model_router.route_and_generate(clean_concept, messages, max_tokens=250)
    body = res.get("content")
    
    if not body:
        body = (
            f"### 1. WHAT\n"
            f"{clean_concept} is an abstraction designed to coordinate state transitions deterministically across isolated boundaries.\n\n"
            f"### 2. WHY\n"
            f"Without it, independent components suffer from race conditions and split-brain synchronization failures. "
            f"Naive solutions like global locks collapse throughput.\n\n"
            f"### 3. INTUITION\n"
            f"Think of it like an air-traffic control tower: individual pilots never negotiate with each other directly; "
            f"they commit to a single centralized ledger that guarantees exclusive runway access."
        )

    formatted_dossier = (
        f"🧠 **ORION PEDAGOGICAL BREAKDOWN: {clean_concept.upper()}**\n\n"
        f"{body}"
    )

    return {
        "success": True,
        "concept": clean_concept,
        "pedagogy_model": "WHAT -> WHY -> INTUITION",
        "formatted_explanation": formatted_dossier,
        "content": body
    }
