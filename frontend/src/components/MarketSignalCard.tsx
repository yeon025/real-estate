import clsx from 'clsx'
import { marketSignal } from '../data/mock'
import { Card, CardHeader } from './ui/Card'

export function MarketSignalCard() {
  return (
    <Card className="flex h-full flex-col">
      <CardHeader
        eyebrow="MARKET SIGNAL"
        title="시장 인사이트"
        right={<span className="rounded border border-[#4d5664] px-2 py-1 text-[11px] text-text-tertiary">{marketSignal.level}</span>}
      />
      <div className="flex items-center gap-3 p-4">
        <div className="h-[5px] flex-1 overflow-hidden rounded-full bg-[#27313e]">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#3985f7] to-[#f04452]"
            style={{ width: `${marketSignal.score}%` }}
          />
        </div>
        <p className="whitespace-nowrap text-[18px] font-semibold text-text-primary">
          {marketSignal.score}
          <span className="text-[11px] font-normal text-text-muted"> / 100</span>
        </p>
      </div>
      <div className="flex flex-col px-4">
        {marketSignal.items.map((item) => (
          <div key={item.label} className="flex items-center justify-between border-b border-[#232b37] py-2.5">
            <span className="text-[11px] text-text-secondary">{item.label}</span>
            <span className={clsx('text-[12px] font-medium', item.tone === 'danger' ? 'text-accent-red' : 'text-[#c8d0dc]')}>
              {item.value}
            </span>
          </div>
        ))}
      </div>
      <div className="p-3.5">
        <div className="rounded-md border border-[#2b3a4d] bg-[#182230] p-3">
          <p className="text-[12px] font-bold text-[#8fc1ff]">{marketSignal.note.title}</p>
          <p className="pt-1.5 text-[11px] leading-[1.6] text-[#778498]">{marketSignal.note.body}</p>
        </div>
      </div>
    </Card>
  )
}
