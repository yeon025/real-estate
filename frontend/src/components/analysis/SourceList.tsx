import clsx from 'clsx'
import { Card, CardHeader } from '../ui/Card'
import type { AnalysisSource } from '../../api/analysis'

const TYPE_LABEL: Record<AnalysisSource['type'], string> = {
  internal: '내부 데이터',
  news: '뉴스',
  policy: '정책',
  economic: '경제지표',
}

function safeUrl(url: string | null) {
  return url && /^https?:\/\//i.test(url) ? url : null
}

export function SourceList({ sources, highlightId }: { sources: AnalysisSource[]; highlightId: string | null }) {
  if (sources.length === 0) return null
  return (
    <Card>
      <CardHeader eyebrow="SOURCES" title="출처" />
      <ul className="divide-y divide-border-2">
        {sources.map((s) => {
          const url = safeUrl(s.url)
          return (
            <li
              key={s.id}
              id={`source-${s.id}`}
              className={clsx('flex items-start gap-3 px-4 py-3', highlightId === s.id && 'bg-[#182230]')}
            >
              <span className="mt-0.5 shrink-0 rounded border border-[#2b3a4d] bg-[#182230] px-1.5 py-px text-[10px] font-medium text-[#8fc1ff]">
                {s.id}
              </span>
              <div className="min-w-0 flex-1">
                {url ? (
                  <a href={url} target="_blank" rel="noopener noreferrer" className="text-[13px] text-text-primary hover:text-accent-blue">
                    {s.title}
                  </a>
                ) : (
                  <p className="text-[13px] text-text-primary">{s.title}</p>
                )}
                <p className="pt-1 text-[11px] text-text-muted">
                  {[TYPE_LABEL[s.type], s.publisher, s.date].filter(Boolean).join(' · ')}
                </p>
                {s.type === 'policy' && (
                  <p className="pt-1 text-[11px] text-text-secondary">
                    {s.effectiveDate ? `시행일 ${s.effectiveDate}` : '시행일 확인되지 않음'}
                  </p>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
