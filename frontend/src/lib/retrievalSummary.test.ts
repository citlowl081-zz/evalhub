import { expect,it } from 'vitest';
import { retrievalSummary } from './retrievalSummary';
it('keeps real misses apart from missing and failed samples',()=>{
 expect(retrievalSummary({rows:[{status:'未命中'},{status:'接口失败'}]})).toBe('0% · 0/1');
 expect(retrievalSummary({rows:[{status:'未采集'}]})).toBe('无有效样本');
 expect(retrievalSummary({rows:[{status:'命中'},{status:'未命中'},{status:'平台失败'}]})).toBe('50% · 1/2');
 expect(retrievalSummary(undefined)).toBe('无检索报告');
});
