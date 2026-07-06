export const DEFAULT_GRAPH_RAG_ENTITY_TYPES = [
  'organization',
  'person',
  'geo',
  'event',
  'category',
];

export const DEFAULT_GRAPH_RAG_CONFIG = {
  use_graphrag: true,
  entity_types: DEFAULT_GRAPH_RAG_ENTITY_TYPES,
  method: 'light',
  community: true,
  resolution: true,
};

export function normalizeGraphRagConfig(config?: Record<string, any>) {
  const entityTypes = config?.entity_types;

  return {
    ...DEFAULT_GRAPH_RAG_CONFIG,
    ...(config || {}),
    entity_types:
      Array.isArray(entityTypes) && entityTypes.length > 0
        ? entityTypes
        : DEFAULT_GRAPH_RAG_ENTITY_TYPES,
    use_graphrag: true,
    method: 'light',
    community: true,
    resolution: true,
  };
}
