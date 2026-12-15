export type Probe = { endpoint: string; kb: string; secret: string; privateNetwork: boolean };

export function knowledgeVersion(input: Probe) {
  const url = new URL(input.endpoint.trim());
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password ||
      url.search || url.hash || !url.pathname.endsWith('/retrieve')) {
    throw new Error('请填写以 /retrieve 结尾且不含认证信息或查询参数的 HTTP 地址');
  }
  if (!input.kb.trim()) throw new Error('请填写知识库 ID');
  if (!/^(env:\/\/[A-Za-z_][A-Za-z_0-9]*|secret:\/\/[\w./-]+)$/.test(input.secret)) {
    throw new Error('仅接受 env:// 或 secret:// 引用');
  }
  return {
    adapterName: 'configurable-http', capabilities: ['RETRIEVAL'], publish: true,
    adapterConfig: {
      endpoint: url.href, method: 'POST', top_k: 3,
      static_fields: { kb_id: input.kb.trim(), top_k: 3 },
      request_mapping: { query: 'query' },
      response_mapping: { retrieval: 'data.items', trace: 'data.trace' },
      secret_ref: input.secret, allowed_hosts: [url.hostname],
      allow_private_networks: input.privateNetwork === true,
    },
  };
}
