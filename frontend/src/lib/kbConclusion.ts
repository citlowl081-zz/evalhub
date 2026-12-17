export function kbConclusion(rows: {status:string;rank?: number}[], topK = 3) {
  const valid = rows.filter(r=>(r.status==='命中' && (r.rank??0)>=1 && (r.rank??0)<=topK)||r.status==='未命中');
  if (!valid.length) return '无法判断：没有有效检索样本，请先检查授权、执行结果和标准证据。';
  const hits = valid.filter(r=>r.status==='命中').length;
  const first = valid.filter(r=>r.rank===1).length;
  const misses = valid.length-hits;
  return [
    '前'+topK+'条找到指定证据 '+hits+'/'+valid.length+' 次，首位命中 '+first+' 次。',
    misses ? '有 '+misses+' 次未命中，先核对文档版本、切片及索引覆盖。' : '这批有效问题均能在前'+topK+'条找到指定证据。',
    hits>first ? '另有 '+(hits-first)+' 次首次命中在第 2 至第 '+topK+' 名，可检查排序。' : '',
    valid.length<rows.length ? '另有 '+(rows.length-valid.length)+' 次无法判定，未计入分母。' : '',
  ].join('');
}
