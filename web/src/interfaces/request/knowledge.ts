export interface ITestRetrievalRequestBody {
  question: string;
  similarity_threshold: number;
  vector_similarity_weight: number;
  rerank_id?: string;
  top_k?: number;
  top_n?: number;
  use_kg?: boolean;
  highlight?: boolean;
  kb_id?: string[];
}

export interface IFetchKnowledgeListRequestBody {
  owner_ids?: string[];
  manageable_only?: boolean;
}

export interface IFetchKnowledgeListRequestParams {
  kb_id?: string;
  keywords?: string;
  page?: number;
  page_size?: number;
}

export interface IFetchDocumentListRequestBody {
  suffix?: string[];
  run_status?: string[];
}
