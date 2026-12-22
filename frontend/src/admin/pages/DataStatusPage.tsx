import { AdminShell } from '../components/AdminShell'
import { CoverageView } from '../components/CoverageView'

export function DataStatusPage() {
  return (
    <AdminShell title="데이터 현황" description="서울 어느 구의 무엇을 수집했고, 지금 데이터베이스에 무엇이 있는지 확인합니다.">
      <CoverageView />
    </AdminShell>
  )
}
