#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
import asyncio
from api.db.services.dialog_service import meta_filter
from rag.prompts.generator import gen_meta_filter


async def apply_meta_data_filter(
    meta_data_filter: dict,
    metas: dict,
    query: str,
    chat_mdl=None,
    doc_ids: list = None,
    resolve_manual_filter=None
) -> list:
    """
    Apply metadata filtering to document IDs based on the filter configuration.
    
    Args:
        meta_data_filter: Filter configuration dict with 'method' key ('auto', 'semi_auto', or 'manual')
        metas: Metadata dictionary mapping metadata keys to value-to-doc-id mappings
        query: User query string
        chat_mdl: Optional chat model for auto filtering
        doc_ids: Initial list of document IDs (can be empty list)
        resolve_manual_filter: Optional function to resolve manual filter variables
    
    Returns:
        List of filtered document IDs
    """
    if doc_ids is None:
        doc_ids = []
    
    if not meta_data_filter or meta_data_filter.get("method") not in ["auto", "semi_auto", "manual"]:
        return doc_ids
    
    method = meta_data_filter.get("method")
    
    if method == "manual":
        # Manual filtering with resolved filter conditions
        if resolve_manual_filter:
            conds = []
            for flt in meta_data_filter.get("manual", []):
                resolved_flt = resolve_manual_filter(flt)
                conds.append(resolved_flt)
        else:
            conds = meta_data_filter.get("manual", [])
        
        if conds:
            logic = meta_data_filter.get("logic", "and")
            filtered_ids = meta_filter(metas, conds, logic)
            doc_ids.extend(filtered_ids)
            if not filtered_ids and conds:
                # Return special marker if no results but filters were applied
                return ["-999"]
    
    elif method in ["auto", "semi_auto"]:
        # Auto filtering using LLM to generate filter conditions
        if chat_mdl:
            loop = asyncio.get_event_loop()
            filters = await loop.run_in_executor(
                None,
                lambda: gen_meta_filter(chat_mdl, metas, query)
            )
            if filters and filters.get("conditions"):
                logic = filters.get("logic", "and")
                filtered_ids = meta_filter(metas, filters["conditions"], logic)
                doc_ids.extend(filtered_ids)
    
    return doc_ids

