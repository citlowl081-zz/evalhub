export function retrievalSummary(review:unknown) {
 const rows=(review as {rows?: {status:string}[]}|undefined)?.rows;
 if(!Array.isArray(rows)) return '无检索报告';
 const hits=rows.filter(r=>r.status==='命中').length;
 const valid=hits+rows.filter(r=>r.status==='未命中').length;
 return valid ? Number((100*hits/valid).toFixed(1))+'% · '+hits+'/'+valid : '无有效样本';
}
