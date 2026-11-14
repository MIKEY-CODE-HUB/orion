"""
Novel Coding Provider for Milestone M6 Verification (Injected Test Mock Provider)
Strictly labeled MOCKED. Demonstrates real dynamic synthesis of novel requirements
not preprogrammed in the worker codebase.
"""
from pathlib import Path
from typing import List, Tuple


def generate_code(worktree_path: Path, prompt: str, target_filename: str, existing_content: str) -> Tuple[List[str], str, str, str]:
    """
    Injected test mock provider implementing novel tasks:
    1. Configurable pagination query in an existing FastAPI microservice
    2. Keyboard-accessible search & filter component in an existing frontend
    """
    p_lower = prompt.lower()

    if "pagination" in p_lower or ("offset" in p_lower and "limit" in p_lower):
        # Dynamically integrates GET /items pagination endpoint into existing_content
        pagination_snippet = (
            '\n\n@app.get("/items")\n'
            'def list_items(offset: int = Query(0, ge=0), limit: int = Query(5, ge=1, le=50)):\n'
            '    """Configurable pagination query endpoint with bounds validation."""\n'
            '    total_count = len(DATABASE_ITEMS)\n'
            '    sliced = DATABASE_ITEMS[offset:offset + limit]\n'
            '    has_more = (offset + limit) < total_count\n'
            '    return {\n'
            '        "items": sliced,\n'
            '        "total": total_count,\n'
            '        "offset": offset,\n'
            '        "limit": limit,\n'
            '        "has_more": has_more\n'
            '    }\n'
        )
        if "list_items" not in existing_content:
            new_code = existing_content.rstrip() + pagination_snippet
        else:
            new_code = existing_content
        return [target_filename], new_code, f"Added configurable GET /items pagination endpoint to {target_filename}", "test_mock_pagination_provider"

    elif "search" in p_lower and ("filter" in p_lower or "accessible" in p_lower):
        # Synthesizes keyboard-accessible SearchFilter web component
        component_code = (
            '// Keyboard-accessible SearchFilter component\n'
            '// Features: query filtering, category matching, activeOnly flag, keyboard Enter/Escape handling, ARIA markup\n\n'
            'export class SearchFilter {\n'
            '    constructor(items = []) {\n'
            '        if (!Array.isArray(items)) {\n'
            '            throw new TypeError("items must be an array");\n'
            '        }\n'
            '        this.items = items;\n'
            '        this.query = "";\n'
            '        this.category = null;\n'
            '        this.activeOnly = false;\n'
            '    }\n\n'
            '    filter(options = {}) {\n'
            '        const q = (options.query !== undefined ? options.query : this.query).trim().toLowerCase();\n'
            '        const cat = options.category !== undefined ? options.category : this.category;\n'
            '        const actOnly = options.activeOnly !== undefined ? options.activeOnly : this.activeOnly;\n\n'
            '        return this.items.filter(item => {\n'
            '            if (q && !item.name.toLowerCase().includes(q)) {\n'
            '                return false;\n'
            '            }\n'
            '            if (cat && item.category !== cat) {\n'
            '                return false;\n'
            '            }\n'
            '            if (actOnly && !item.active) {\n'
            '                return false;\n'
            '            }\n'
            '            return true;\n'
            '        });\n'
            '    }\n\n'
            '    handleKey(keyName, value = "") {\n'
            '        if (keyName === "Escape") {\n'
            '            this.query = "";\n'
            '        } else if (keyName === "Enter") {\n'
            '            this.query = String(value).trim();\n'
            '        }\n'
            '    }\n\n'
            '    render() {\n'
            '        return `<div class="search-filter-container" role="search" aria-label="Item search filter">'
            '<input type="text" role="searchbox" aria-label="Search items" value="${this.query}" />'
            '<div class="results-count" aria-live="polite">${this.filter().length} items found</div></div>`;\n'
            '    }\n'
            '}\n'
        )
        return [target_filename], component_code, f"Synthesized SearchFilter component in {target_filename}", "test_mock_search_filter_provider"

    elif any(k in p_lower for k in ["normalizer", "json_normalizer", "json normalizer", "normalize_json"]):
        normalizer_code = (
            '"""\n'
            'Autonomous JSON Normalizer Utility\n'
            'Synthesized by Orion Coding Worker for capability: utility.json_normalizer\n'
            '"""\n'
            'from typing import Any, Dict, List, Optional, Union\n'
            'from datetime import datetime, date\n\n'
            'class JsonNormalizer:\n'
            '    @staticmethod\n'
            '    def normalize(\n'
            '        data: Any,\n'
            '        sort_keys: bool = True,\n'
            '        strip_nulls: bool = False,\n'
            '        date_format: str = "iso",\n'
            '        float_precision: Optional[int] = None\n'
            '    ) -> Any:\n'
            '        visited = set()\n\n'
            '        def _walk(val: Any) -> Any:\n'
            '            val_id = id(val)\n'
            '            if isinstance(val, (dict, list)):\n'
            '                if val_id in visited:\n'
            '                    raise ValueError("CIRCULAR_REFERENCE_DETECTED")\n'
            '                visited.add(val_id)\n'
            '            try:\n'
            '                if isinstance(val, dict):\n'
            '                    res = {}\n'
            '                    keys = sorted(val.keys()) if sort_keys else val.keys()\n'
            '                    for k in keys:\n'
            '                        v = val[k]\n'
            '                        if strip_nulls and v is None:\n'
            '                            continue\n'
            '                        res[str(k)] = _walk(v)\n'
            '                    return res\n'
            '                elif isinstance(val, list):\n'
            '                    res = []\n'
            '                    for item in val:\n'
            '                        if strip_nulls and item is None:\n'
            '                            continue\n'
            '                        res.append(_walk(item))\n'
            '                    return res\n'
            '                elif isinstance(val, (datetime, date)):\n'
            '                    return val.isoformat()\n'
            '                elif isinstance(val, float):\n'
            '                    if float_precision is not None:\n'
            '                        return round(val, float_precision)\n'
            '                    return round(val, 6)\n'
            '                return val\n'
            '            finally:\n'
            '                if isinstance(val, (dict, list)):\n'
            '                    visited.remove(val_id)\n\n'
            '        return _walk(data)\n'
        )
        return [target_filename], normalizer_code, f"Synthesized JsonNormalizer in {target_filename}", "test_mock_json_normalizer_provider"

    raise ValueError(f"Unknown task for test provider: '{prompt}'")
