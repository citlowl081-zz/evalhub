import {expect,it} from 'vitest';
import { linkedSample } from './retrievalRecord';
it('only displays a sample linked by an unambiguous trace',()=>{
 const a={traceId:'a'},b={traceId:'b'};
 expect(linkedSample([b,a],'a')).toBe(a);
 expect(linkedSample([a,a],'a')).toBeUndefined();
 expect(linkedSample([b],'a')).toBeUndefined();
 expect(linkedSample([{}],'')).toBeUndefined();
});
