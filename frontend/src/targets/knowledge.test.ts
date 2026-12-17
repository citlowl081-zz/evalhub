import { expect, it } from 'vitest';
import { knowledgeVersion } from './knowledge';

const input = { endpoint: 'https://example.org/retrieve', kb: 'kb-a', secret: 'env://TEST_REF', privateNetwork: false };
it('freezes the independent probe without sending evidence or requesting excerpts', () => {
  const version = knowledgeVersion(input);
  expect(version.adapterConfig.static_fields).toEqual({ kb_id: 'kb-a', top_k: 3 });
  expect(version.adapterConfig.request_mapping).toEqual({ query: 'query' });
  expect(version.adapterConfig.response_mapping).toEqual({ retrieval: 'data.items', trace: 'data.trace' });
  expect(version.adapterConfig.allowed_hosts).toEqual(['example.org']);
  expect(version.adapterConfig.allow_private_networks).toBe(false);
});
it('rejects raw credentials, invalid URLs and empty knowledge base', () => {
  for (const change of [{ secret: 'plain' }, { endpoint: 'https://a:b@example.org/retrieve' }, { endpoint: 'https://example.org/retrieve?key=value' }, { kb: ' ' }]) {
    expect(() => knowledgeVersion({ ...input, ...change })).toThrow();
  }
});
