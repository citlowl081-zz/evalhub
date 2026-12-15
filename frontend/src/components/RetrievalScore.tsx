import {useQuery} from '@tanstack/react-query';
import {Link} from 'react-router-dom';
import {api} from '../api/client';
import {retrievalSummary} from '../lib/retrievalSummary';
import {useSession} from '../session';
export function RetrievalScore({runId,status}:{runId:string;status:string}) {
 const {session}=useSession();
 const projectId=session?.projectId??'';
 const ready=['COMPLETED','COMPLETED_WITH_ERRORS'].includes(status);
 const report=useQuery({queryKey:['report',projectId,runId,'rag'],enabled:ready&&!!projectId&&!!runId,staleTime:60000,queryFn:({signal})=>api.report(session?.token??'',projectId,runId,signal)});
 if(!ready)return <span>{['PENDING','RUNNING','QUEUED'].includes(status)?'评测中':'暂无成绩'}</span>;
 return <Link to={'/runs/'+runId+'?tab=rag'} onClick={event=>event.stopPropagation()}>{report.isLoading?'读取中…':report.isError?'报告加载失败':retrievalSummary(report.data?.knowledgeReview)}</Link>;
}
