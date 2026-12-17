import type {Review} from '../components/KnowledgeReview';
export function reportIO(sample: Pick<Review['rows'][number],'question'|'items'|'status'>) {
 return {input: sample.question, output: sample.items.length || sample.status==='未命中' ? sample.items.map(i=>({rank:i.rank,document:i.documentName||i.documentId,version:i.documentVersion,chunkId:i.chunkId,content:i.content})) : undefined};
}
