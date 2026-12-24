import { useEffect, useState } from 'react'
import { Icon } from '../ui/Icon'
import { useApartment } from '../../context/ApartmentContext'
import { searchComplexes } from '../../api/endpoints'
import type { ApiComplex } from '../../types'

export function SearchModal() {
  const { searchModal, closeSearchModal, addFavorite } = useApartment()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<ApiComplex[]>([])
  const [searching, setSearching] = useState(false)

  useEffect(() => {
    if (!searchModal) setQuery('')
  }, [searchModal])

  useEffect(() => {
    if (!searchModal) return
    setSearching(true)
    const handle = setTimeout(() => {
      searchComplexes(query)
        .then((res) => setResults(res.items))
        .finally(() => setSearching(false))
    }, 250)
    return () => clearTimeout(handle)
  }, [searchModal, query])

  if (!searchModal) return null

  return (
    <div
      className="fixed inset-0 z-[100] grid place-items-start justify-items-center bg-[#05070bb8] pt-[11vh] backdrop-blur-[5px]"
      onMouseDown={closeSearchModal}
    >
      <div
        className="flex max-h-[min(640px,76vh)] w-[min(540px,calc(100vw-30px))] flex-col overflow-hidden rounded-[10px] border border-[#394454] bg-[#141a24] shadow-[0_24px_80px_rgba(0,0,0,0.73)]"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex shrink-0 items-center justify-between border-b border-border-1 px-[18px] py-[17px]">
          <div>
            <span className="mb-1 block text-[8px] text-[#667286]">관심 아파트 추가</span>
            <strong className="text-[14px] font-semibold text-text-primary">아파트 검색</strong>
          </div>
          <button type="button" onClick={closeSearchModal} className="text-[#788497]" aria-label="닫기">
            <Icon name="close" />
          </button>
        </div>

        <div className="m-3.5 flex h-[46px] shrink-0 items-center gap-2.5 rounded-md border border-[#3a4657] bg-[#0e131b] px-3.5 text-[#687588] focus-within:border-[#4d88ce]">
          <Icon name="search" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="단지명 또는 지역으로 검색"
            className="flex-1 bg-transparent text-[11px] text-[#dfe5ed] outline-none placeholder:text-[#566174]"
          />
        </div>

        <div className="scroll-hover overscroll-contain flex-1 overflow-y-auto px-3.5 pb-3">
          <span className="block px-0.5 pb-1.5 text-[10px] text-[#5e6a7d]">
            {searching ? '검색 중...' : `검색 결과 ${results.length}개`}
          </span>
          {results.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => addFavorite(c)}
              className="flex w-full items-center gap-2.5 border-t border-[#242d39] px-2 py-2.5 text-left hover:bg-[#1a222e]"
            >
              <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-[#202c3c] text-[#73adf3]">
                <Icon name="building" size={16} />
              </div>
              <span className="flex-1">
                <strong className="block text-[13px] font-normal text-text-primary">{c.name}</strong>
              </span>
              <Icon name="plus" className="text-[#596678]" />
            </button>
          ))}
        </div>

        <p className="shrink-0 border-t border-border-1 bg-[#111720] px-4 py-2.5 text-[10px] text-[#5d697c]">
          검색 결과는 실제로 수집된 단지만 표시됩니다. 현재는 서울 지역만 제공합니다.
        </p>
      </div>
    </div>
  )
}
