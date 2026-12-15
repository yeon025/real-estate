export type DealType = '매매' | '전세' | '월세'

export interface Transaction {
  date: string
  type: DealType
  area: string
  floor: string
  deposit: string
  rent: string
  amount: string
  dealingType: string | null
  cancelled: boolean
  cancelledDate: string | null
  contractType: string | null
  contractTerm: string | null
}

export interface MonthlyPricePoint {
  month: string
  sale: number | null
  jeonse: number | null
  monthlyDeposit: number | null
}

export interface MonthlyVolumePoint {
  month: string
  volume: number
}

export interface OfficialValuePoint {
  year: string
  value: number
  display: string
}

export interface ApiComplex {
  id: string
  name: string
  address: string | null
  roadAddress: string | null
  households: number | null
  builtDate: string | null
  sigunguCode: string | null
  bjdCode: string | null
  saleType: string | null
}

export interface ApiTransaction {
  date: string
  type: DealType
  area: number | null
  floor: number | null
  deposit: number | null
  rent: number | null
  amount: number | null
  dealingType: string | null
  cancelled: boolean
  cancelledDate: string | null
  contractType: string | null
  contractTerm: string | null
}

export interface ApiStats {
  dealType: DealType
  count: number
  avg: number | null
  median: number | null
  max: number | null
  min: number | null
}

export interface ApiMonthlyPoint {
  month: string
  date: string
  avgAmount: number
  volume: number
  max: number
  min: number
}

export interface ApiOfficialPriceUnit {
  dongNm: string
  hoNm: string
  excluUseAr: number | null
}

export interface ApiOfficialPriceHistoryPoint {
  year: string
  dongNm: string
  hoNm: string
  value: number
  changePct: number | null
}

export interface ApiPreferredUnit {
  dongNm: string | null
  hoNm: string | null
}
