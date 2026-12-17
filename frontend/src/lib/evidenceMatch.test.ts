import {it,expect} from 'vitest';
import {copyRank} from './evidenceMatch';
it('checks document, version, chunk and quote; name alone cannot qualify',()=>{
 const a={documentId:'copy',documentVersion:'1',chunkId:'b',rank:2};const g={...a,quote:'标准'};
 expect(copyRank([a],[{locator:g}],'标准')).toBe(2);
 expect(copyRank([{...a,documentVersion:'2'}],[{locator:g}],'标准')).toBeUndefined();
 expect(copyRank([a],[{locator:g}],'不同')).toBeUndefined();
 expect(copyRank([a],[{locator:{}}],undefined)).toBeUndefined();
});
