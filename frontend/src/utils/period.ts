export const RANGE_OPTIONS = ['3M', '6M', '1Y', '3Y', '5Y', 'ALL']

export const RANGE_TO_PERIOD: Record<string, string> = {
  '3M': '최근 3개월',
  '6M': '최근 6개월',
  '1Y': '최근 1년',
  '3Y': '최근 3년',
  '5Y': '최근 5년',
  ALL: '전체',
}

export const WEEKLY_TREND_RANGES = new Set(['3M', '6M'])
