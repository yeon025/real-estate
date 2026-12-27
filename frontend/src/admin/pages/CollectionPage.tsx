import { useEffect, useRef, useState } from "react";
import clsx from "clsx";
import { AdminShell } from "../components/AdminShell";
import { AdminIcon } from "../components/AdminIcon";
import { AdminPanel, AdminPanelHead } from "../components/AdminPanel";
import { ConfirmModal } from "../components/ConfirmModal";
import {
  collectApply,
  collectCall,
  getRentCoverage,
  getSaleCoverage,
  type CollectApplyResponse,
  type CollectCallResponse,
} from "../api/adminApi";
import { searchComplexesByRegion } from "../../api/endpoints";
import { JOB_KIND_META } from "../meta";
import {
  REGION_SIDO,
  findDistrictLabel,
  findSidoByDistrictCode,
} from "../regionCodes";
import type { JobKind } from "../types";

// 공시가격(official_price)은 더 이상 관리자 페이지에서 수집하지 않고 사용자 페이지에서 실시간으로
// 조회한다. 정리(cleanup)는 이 페이지의 call→apply 흐름이 아니라 "데이터 현황" 화면에서 구 단위로
// 시작한다(JobKind 자체는 과거 수집 이력 표시용으로 남겨두되, 새로 시작할 수 있는 종류에서는 뺀다).
type LaunchableKind = Exclude<JobKind, "official_price" | "cleanup">;
import type { ApiComplex } from "../../types";

interface BatchJobSpec {
  key: string;
  label: string;
  params: Record<string, unknown>;
}
interface BatchItem extends BatchJobSpec {
  state:
    | "pending"
    | "running"
    | "previewed"
    | "applying"
    | "success"
    | "failed";
  jobId?: number;
  previewCount?: number;
  reused?: boolean;
  added?: number;
  updated?: number;
  error?: string;
  warning?: string;
}
interface BatchState {
  title: string;
  kind: LaunchableKind;
  items: BatchItem[];
}

const MAX_BATCH_JOBS = 300;
// 국토교통부 실거래가 공개 시작월(신규 지역의 기본 시작월) - 매매는 2006년 1월, 전월세는
// 확정일자 신고 기반 공개가 시작된 2011년 1월 계약분부터.
const SALE_DATA_START_YM = "200601";
const RENT_DATA_START_YM = "201101";

function parseYYYYMM(raw: string): { y: number; m: number } | null {
  const match = /^(\d{4})(\d{2})$/.exec(raw.trim());
  if (!match) return null;
  const m = Number(match[2]);
  if (m < 1 || m > 12) return null;
  return { y: Number(match[1]), m };
}

function formatYYYYMM(raw: string) {
  return raw.length === 6 ? `${raw.slice(0, 4)}-${raw.slice(4)}` : raw;
}

// raw(YYYYMM)에서 deltaMonths만큼 이동한 YYYYMM. 음수면 과거로.
function shiftMonth(raw: string, deltaMonths: number): string {
  const parsed = parseYYYYMM(raw);
  if (!parsed) return raw;
  const total = parsed.y * 12 + (parsed.m - 1) + deltaMonths;
  const y = Math.floor(total / 12);
  const m = ((total % 12) + 12) % 12;
  return `${y}${String(m + 1).padStart(2, "0")}`;
}

// from~to(둘 다 YYYYMM) 사이 모든 월을 순서대로 나열. 역순으로 입력해도 바로잡아서 처리.
function monthsBetween(fromRaw: string, toRaw: string): string[] {
  const from = parseYYYYMM(fromRaw);
  const to = parseYYYYMM(toRaw);
  if (!from || !to) return [];
  let a = from.y * 12 + (from.m - 1);
  let b = to.y * 12 + (to.m - 1);
  if (a > b) [a, b] = [b, a];
  const months: string[] = [];
  for (let v = a; v <= b; v++) {
    months.push(
      `${Math.floor(v / 12)}${String((v % 12) + 1).padStart(2, "0")}`,
    );
  }
  return months;
}

// RegionPicker의 값("ALL:시도코드" 또는 구/군 코드)에서 실제로 순회할 구/군 목록을 뽑아낸다.
function resolveDistricts(value: string): {
  districts: { code: string; name: string }[];
  isAll: boolean;
  sidoName: string;
} {
  const isAll = value.startsWith("ALL:");
  if (isAll) {
    const sido = REGION_SIDO.find((s) => s.code === value.slice(4));
    return {
      districts: sido?.districts ?? [],
      isAll: true,
      sidoName: sido?.name ?? "",
    };
  }
  const sido = findSidoByDistrictCode(value);
  const district = sido?.districts.find((d) => d.code === value);
  return {
    districts: [{ code: value, name: district?.name ?? value }],
    isAll: false,
    sidoName: "",
  };
}

// 선택된 지역(전체 구/군 포함)과 월 범위를 조합해 실제로 호출할 (지역, 월) 작업 목록을 만든다.
function buildSaleRentJobs(
  lawdValue: string,
  fromRaw: string,
  toRaw: string,
): { jobs: BatchJobSpec[]; title: string } {
  const months = monthsBetween(fromRaw, toRaw);
  const { districts, isAll, sidoName } = resolveDistricts(lawdValue);

  const multi = districts.length > 1 || months.length > 1;
  const jobs: BatchJobSpec[] = districts.flatMap((d) =>
    months.map((m) => ({
      key: `${d.code}-${m}`,
      label: multi ? `${d.name} ${formatYYYYMM(m)}` : d.name,
      params: { lawd_cd: d.code, deal_ymd: m },
    })),
  );

  const title =
    isAll && months.length > 1
      ? `${sidoName} 전체 × ${months.length}개월`
      : isAll
        ? `${sidoName} 전체`
        : months.length > 1
          ? `${districts[0]?.name ?? ""} ${months.length}개월`
          : "";

  return { jobs, title };
}

// 단지목록은 월 범위가 없어 지역(전체 구/군 포함)만으로 작업 목록을 만든다.
function buildComplexListJobs(sigunguValue: string): {
  jobs: BatchJobSpec[];
  title: string;
} {
  const { districts, isAll, sidoName } = resolveDistricts(sigunguValue);
  const jobs: BatchJobSpec[] = districts.map((d) => ({
    key: d.code,
    label: d.name,
    params: { sigungu_code: d.code },
  }));
  const title = isAll ? `${sidoName} 전체` : "";
  return { jobs, title };
}

// 단지상세는 kapt_code 단위라 지역으로 직접 조회할 수 없다. 대신 이미 '단지목록'으로 수집되어
// DB에 있는 단지들 중, 선택한 지역 범위에 속한 단지를 찾아 그 kaptCode들로 작업 목록을 만든다.
async function buildComplexInfoJobs(
  regionValue: string,
  kaptValue: string,
): Promise<{ jobs: BatchJobSpec[]; title: string }> {
  if (kaptValue !== "ALL" && kaptValue !== "MISSING") {
    return {
      jobs: [
        {
          key: kaptValue,
          label: kaptValue,
          params: { kapt_code: kaptValue },
        },
      ],
      title: "",
    };
  }

  const missingOnly = kaptValue === "MISSING";
  const isAll = regionValue.startsWith("ALL:");
  const res = isAll
    ? await searchComplexesByRegion({
        sigunguPrefix: regionValue.slice(4),
        missingInfo: missingOnly,
        limit: 1000,
      })
    : await searchComplexesByRegion({
        sigunguCode: regionValue,
        missingInfo: missingOnly,
        limit: 1000,
      });

  const jobs: BatchJobSpec[] = res.items.map((c) => ({
    key: c.id,
    label: c.name,
    params: { kapt_code: c.id },
  }));
  const regionLabel = isAll
    ? REGION_SIDO.find((s) => s.code === regionValue.slice(4))?.name ?? ""
    : findDistrictLabel(regionValue) ?? "";
  const title = missingOnly ? `${regionLabel} 미수집 단지` : `${regionLabel} 전체 단지`;
  return { jobs, title };
}

// 재매칭은 지역(전체 구/군 포함) × 대상(매매/전월세/둘 다)으로 작업 목록을 만든다.
// 외부 API 호출이 없어 월 범위 개념도 없다.
function buildRematchJobs(
  sigunguValue: string,
  target: string,
): { jobs: BatchJobSpec[]; title: string } {
  const { districts, isAll, sidoName } = resolveDistricts(sigunguValue);
  const targets = target === "both" ? ["sale", "rent"] : [target];
  const multi = districts.length > 1 || targets.length > 1;
  const jobs: BatchJobSpec[] = districts.flatMap((d) =>
    targets.map((t) => ({
      key: `${d.code}-${t}`,
      label: multi ? `${d.name} ${t === "sale" ? "매매" : "전월세"}` : d.name,
      params: { sgg_cd: d.code, target: t },
    })),
  );
  const title = isAll ? `${sidoName} 전체` : "";
  return { jobs, title };
}

type FieldType = "text" | "number" | "checkbox" | "region" | "complex" | "select";
interface Field {
  key: string;
  label: string;
  type: FieldType;
  defaultValue: string | number | boolean;
  optional?: boolean;
  options?: { value: string; label: string }[];
}

const now = new Date();
const currentYYYYMM = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, "0")}`;

const FIELDS: Record<LaunchableKind, Field[]> = {
  sale: [
    { key: "lawd_cd", label: "지역", type: "region", defaultValue: "11680" },
    {
      key: "deal_ymd_from",
      label: "계약년월 시작 (YYYYMM)",
      type: "text",
      defaultValue: currentYYYYMM,
    },
    {
      key: "deal_ymd_to",
      label: "계약년월 종료 (YYYYMM)",
      type: "text",
      defaultValue: currentYYYYMM,
    },
  ],
  rent: [
    { key: "lawd_cd", label: "지역", type: "region", defaultValue: "11680" },
    {
      key: "deal_ymd_from",
      label: "계약년월 시작 (YYYYMM)",
      type: "text",
      defaultValue: currentYYYYMM,
    },
    {
      key: "deal_ymd_to",
      label: "계약년월 종료 (YYYYMM)",
      type: "text",
      defaultValue: currentYYYYMM,
    },
  ],
  complex_list: [
    {
      key: "sigungu_code",
      label: "지역",
      type: "region",
      defaultValue: "11680",
    },
  ],
  complex_info: [
    {
      key: "region_scope",
      label: "지역",
      type: "region",
      defaultValue: "11680",
    },
    { key: "kapt_code", label: "단지", type: "complex", defaultValue: "ALL" },
  ],
  // 외부 API를 부르지 않고, 이미 저장된 거래 중 complex_id가 비어 있는 것만 DB 안에서
  // 다시 매칭한다 - 단지 기본정보를 새로 채운 뒤 이어서 실행하면 효과가 있다.
  rematch: [
    {
      key: "sigungu_code",
      label: "지역",
      type: "region",
      defaultValue: "11680",
    },
    {
      key: "target",
      label: "대상",
      type: "select",
      defaultValue: "both",
      options: [
        { value: "both", label: "매매 + 전월세" },
        { value: "sale", label: "매매" },
        { value: "rent", label: "전월세" },
      ],
    },
  ],
};

const ALL_KINDS: LaunchableKind[] = [
  "complex_list",
  "complex_info",
  "sale",
  "rent",
  "rematch",
];

const SELECT_CLASS =
  "h-8 w-full rounded border border-border-4 bg-surface-3 px-1.5 text-[11px] text-[#a0aabc] outline-none";

function RegionPicker({
  value,
  onChange,
}: {
  value: string;
  onChange: (code: string) => void;
}) {
  const isAll = value.startsWith("ALL:");

  const [sidoCode, setSidoCode] = useState(
    () =>
      (isAll ? value.slice(4) : findSidoByDistrictCode(value)?.code) ??
      REGION_SIDO[0].code,
  );

  useEffect(() => {
    if (isAll) {
      setSidoCode(value.slice(4));
      return;
    }
    const matched = findSidoByDistrictCode(value);
    if (matched) setSidoCode(matched.code);
  }, [value, isAll]);

  const sido = REGION_SIDO.find((s) => s.code === sidoCode) ?? REGION_SIDO[0];
  const districtCode = isAll
    ? "ALL"
    : sido.districts.some((d) => d.code === value)
      ? value
      : sido.districts[0].code;

  return (
    <div>
      <div className="grid grid-cols-2 gap-1.5">
        <select
          value={sidoCode}
          onChange={(e) => {
            const nextSido =
              REGION_SIDO.find((s) => s.code === e.target.value) ??
              REGION_SIDO[0];
            setSidoCode(nextSido.code);
            onChange(nextSido.districts[0].code);
          }}
          className={SELECT_CLASS}
        >
          {REGION_SIDO.map((s) => (
            <option key={s.code} value={s.code}>
              {s.name}
            </option>
          ))}
        </select>
        <select
          value={districtCode}
          onChange={(e) =>
            onChange(
              e.target.value === "ALL" ? `ALL:${sido.code}` : e.target.value,
            )
          }
          className={SELECT_CLASS}
        >
          <option value="ALL">전체</option>
          {sido.districts.map((d) => (
            <option key={d.code} value={d.code}>
              {d.name}
            </option>
          ))}
        </select>
      </div>
      <p className="mt-1 text-[9px] text-[#596476]">
        {isAll
          ? `LAWD_CD: ${sido.name} 전체 ${sido.districts.length}개 구/군을 순서대로 수집`
          : `LAWD_CD: ${districtCode}`}
      </p>
    </div>
  );
}

// 선택된 지역 범위(regionValue)에서 이미 '단지목록'으로 수집되어 DB에 있는 단지들만 골라 보여준다.
function ComplexPicker({
  regionValue,
  value,
  onChange,
}: {
  regionValue: string;
  value: string;
  onChange: (v: string) => void;
}) {
  const [complexes, setComplexes] = useState<ApiComplex[]>([]);
  const [missingCount, setMissingCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setMissingCount(null);
    const isAll = regionValue.startsWith("ALL:");
    const regionParams = isAll
      ? { sigunguPrefix: regionValue.slice(4) }
      : { sigunguCode: regionValue };
    Promise.all([
      searchComplexesByRegion({ ...regionParams, limit: 1000 }),
      searchComplexesByRegion({ ...regionParams, missingInfo: true, limit: 1000 }),
    ])
      .then(([all, missing]) => {
        if (cancelled) return;
        setComplexes(all.items);
        setMissingCount(missing.items.length);
      })
      .catch(() => {
        if (!cancelled) {
          setComplexes([]);
          setMissingCount(null);
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [regionValue]);

  return (
    <div>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={SELECT_CLASS}
        disabled={loading}
      >
        <option value="ALL">
          전체 ({loading ? "..." : complexes.length}개 단지)
        </option>
        <option value="MISSING">
          수집 안 한 단지만 ({loading || missingCount === null ? "..." : missingCount}개)
        </option>
        {complexes.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </select>
      {!loading && complexes.length === 0 && (
        <p className="mt-1 text-[9px] text-accent-red">
          이 지역에 수집된 단지가 없습니다. 먼저 단지목록을 수집하세요.
        </p>
      )}
    </div>
  );
}

function defaultValues(
  kind: LaunchableKind,
): Record<string, string | number | boolean> {
  return Object.fromEntries(FIELDS[kind].map((f) => [f.key, f.defaultValue]));
}

export function CollectionPage() {
  const [tab, setTab] = useState<LaunchableKind>("complex_list");
  const [values, setValues] = useState<
    Record<string, string | number | boolean>
  >(defaultValues("complex_list"));
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<CollectCallResponse | null>(null);
  const [applying, setApplying] = useState(false);
  const [applied, setApplied] = useState<CollectApplyResponse | null>(null);
  const [jsonOpen, setJsonOpen] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [batchState, setBatchState] = useState<BatchState | null>(null);
  const [batchError, setBatchError] = useState<string | null>(null);
  const [batchApplying, setBatchApplying] = useState(false);
  const [batchConfirm, setBatchConfirm] = useState(false);
  const [stopRequested, setStopRequested] = useState(false);
  const batchStopRef = useRef(false);

  const switchTab = (kind: LaunchableKind) => {
    setTab(kind);
    setValues(defaultValues(kind));
    setResult(null);
    setApplied(null);
    setBatchState(null);
    setBatchError(null);
  };

  const setField = (key: string, value: string | number | boolean) =>
    setValues((prev) => ({ ...prev, [key]: value }));

  // 매매/전월세 탭에서 지역이 정해지면 시작월을 자동으로 채운다: 그 지역을 처음 수집하면 실거래가
  // 공개 시작월부터, 이미 수집된 적이 있으면 최신 수집월에서 몇 개월 당겨온 월부터
  // (사후 정정/취소·지연 신고가 들어올 수 있어 겹쳐서 다시 받는다 - 전월세는 확정일자 신고라
  // 매매보다 더 늦게 들어오는 경우가 많아 3개월, 매매는 2개월).
  useEffect(() => {
    if (tab !== "sale" && tab !== "rent") return;
    const lawdCd = String(values.lawd_cd ?? "");
    if (!lawdCd || lawdCd.startsWith("ALL:")) return;
    let cancelled = false;
    const fetchCoverage = tab === "sale" ? getSaleCoverage : getRentCoverage;
    const startYm = tab === "sale" ? SALE_DATA_START_YM : RENT_DATA_START_YM;
    const overlapMonths = tab === "sale" ? -2 : -3;
    fetchCoverage(lawdCd).then((res) => {
      if (cancelled) return;
      setField(
        "deal_ymd_from",
        res.latestYm ? shiftMonth(res.latestYm, overlapMonths) : startYm,
      );
    });
    return () => {
      cancelled = true;
    };
  }, [tab, values.lawd_cd]);

  const buildParams = () => {
    const params: Record<string, unknown> = {};
    for (const field of FIELDS[tab]) {
      const v = values[field.key];
      if (field.optional && (v === "" || v == null)) continue;
      params[field.key] = field.type === "number" ? Number(v) : v;
    }
    return params;
  };

  // 1단계: 각 작업을 호출+검증만 하고 jobId/previewCount를 저장한다. DB에는 아직 반영하지 않는다.
  const runBatchPreview = async (
    kind: LaunchableKind,
    jobs: BatchJobSpec[],
    title: string,
  ) => {
    batchStopRef.current = false;
    setStopRequested(false);
    setBatchState({
      title,
      kind,
      items: jobs.map((j) => ({ ...j, state: "pending" })),
    });
    setLoading(true);
    try {
      for (let i = 0; i < jobs.length; i++) {
        if (batchStopRef.current) break;
        const job = jobs[i];
        setBatchState(
          (prev) =>
            prev && {
              ...prev,
              items: prev.items.map((it, idx) =>
                idx === i ? { ...it, state: "running" } : it,
              ),
            },
        );
        try {
          const callRes = await collectCall(kind, job.params);
          if (callRes.state === "previewed" && callRes.previewCount > 0) {
            setBatchState(
              (prev) =>
                prev && {
                  ...prev,
                  items: prev.items.map((it, idx) =>
                    idx === i
                      ? {
                          ...it,
                          state: "previewed",
                          jobId: callRes.jobId,
                          previewCount: callRes.previewCount,
                          reused: callRes.reused,
                          warning: callRes.errorTitle ?? undefined,
                        }
                      : it,
                  ),
                },
            );
          } else {
            setBatchState(
              (prev) =>
                prev && {
                  ...prev,
                  items: prev.items.map((it, idx) =>
                    idx === i
                      ? {
                          ...it,
                          state: "failed",
                          error: callRes.errorTitle ?? "반영 대상 없음",
                        }
                      : it,
                  ),
                },
            );
          }
        } catch {
          setBatchState(
            (prev) =>
              prev && {
                ...prev,
                items: prev.items.map((it, idx) =>
                  idx === i
                    ? { ...it, state: "failed", error: "요청 실패" }
                    : it,
                ),
              },
          );
        }
      }
    } finally {
      setLoading(false);
    }
  };

  // 2단계: 미리보기를 통과한(previewed) 작업들만 실제로 DB에 반영한다.
  const runBatchApply = async () => {
    if (!batchState) return;
    batchStopRef.current = false;
    setStopRequested(false);
    setBatchApplying(true);
    try {
      for (let i = 0; i < batchState.items.length; i++) {
        if (batchStopRef.current) break;
        const it = batchState.items[i];
        if (it.state !== "previewed" || it.jobId == null) continue;
        setBatchState(
          (prev) =>
            prev && {
              ...prev,
              items: prev.items.map((x, idx) =>
                idx === i ? { ...x, state: "applying" } : x,
              ),
            },
        );
        try {
          const applyRes = await collectApply(it.jobId);
          setBatchState(
            (prev) =>
              prev && {
                ...prev,
                items: prev.items.map((x, idx) =>
                  idx === i
                    ? {
                        ...x,
                        state: "success",
                        added: applyRes.addedCount,
                        updated: applyRes.updatedCount,
                      }
                    : x,
                ),
              },
          );
        } catch {
          setBatchState(
            (prev) =>
              prev && {
                ...prev,
                items: prev.items.map((x, idx) =>
                  idx === i ? { ...x, state: "failed", error: "반영 실패" } : x,
                ),
              },
          );
        }
      }
    } finally {
      setBatchApplying(false);
    }
  };

  // 미리보기(call) 단계에서 실패한 항목만 같은 자리에서 다시 호출한다. 성공/반영 완료된
  // 항목은 건드리지 않고, 다시 "previewed"가 되면 기존 "데이터베이스 반영" 버튼으로 이어서
  // 처리할 수 있다 (runBatchApply는 previewed 상태인 항목만 반영하므로 그대로 재사용된다).
  const retryFailedItems = async () => {
    if (!batchState) return;
    const failedIdx = batchState.items
      .map((it, idx) => (it.state === "failed" ? idx : -1))
      .filter((idx) => idx !== -1);
    if (failedIdx.length === 0) return;
    batchStopRef.current = false;
    setStopRequested(false);
    setLoading(true);
    try {
      for (const idx of failedIdx) {
        if (batchStopRef.current) break;
        const job = batchState.items[idx];
        setBatchState(
          (prev) =>
            prev && {
              ...prev,
              items: prev.items.map((it, i) =>
                i === idx
                  ? { ...it, state: "running", error: undefined, warning: undefined }
                  : it,
              ),
            },
        );
        try {
          const callRes = await collectCall(batchState.kind, job.params);
          if (callRes.state === "previewed" && callRes.previewCount > 0) {
            setBatchState(
              (prev) =>
                prev && {
                  ...prev,
                  items: prev.items.map((it, i) =>
                    i === idx
                      ? {
                          ...it,
                          state: "previewed",
                          jobId: callRes.jobId,
                          previewCount: callRes.previewCount,
                          reused: callRes.reused,
                          warning: callRes.errorTitle ?? undefined,
                        }
                      : it,
                  ),
                },
            );
          } else {
            setBatchState(
              (prev) =>
                prev && {
                  ...prev,
                  items: prev.items.map((it, i) =>
                    i === idx
                      ? {
                          ...it,
                          state: "failed",
                          error: callRes.errorTitle ?? "반영 대상 없음",
                        }
                      : it,
                  ),
                },
            );
          }
        } catch {
          setBatchState(
            (prev) =>
              prev && {
                ...prev,
                items: prev.items.map((it, i) =>
                  i === idx
                    ? { ...it, state: "failed", error: "요청 실패" }
                    : it,
                ),
              },
          );
        }
      }
    } finally {
      setLoading(false);
    }
  };

  const callApi = async () => {
    setBatchError(null);

    const regionJobs =
      tab === "sale" || tab === "rent"
        ? buildSaleRentJobs(
            String(values.lawd_cd ?? ""),
            String(values.deal_ymd_from ?? ""),
            String(values.deal_ymd_to ?? ""),
          )
        : tab === "complex_list"
          ? buildComplexListJobs(String(values.sigungu_code ?? ""))
          : tab === "rematch"
            ? buildRematchJobs(
                String(values.sigungu_code ?? ""),
                String(values.target ?? "both"),
              )
            : null;

    if (regionJobs) {
      const { jobs, title } = regionJobs;
      if (jobs.length === 0 || jobs.length > MAX_BATCH_JOBS) return;
      if (jobs.length > 1) {
        setResult(null);
        setApplied(null);
        await runBatchPreview(tab, jobs, title);
        return;
      }
      setBatchState(null);
      setLoading(true);
      setResult(null);
      setApplied(null);
      try {
        const res = await collectCall(tab, jobs[0].params);
        setResult(res);
      } finally {
        setLoading(false);
      }
      return;
    }

    if (tab === "complex_info") {
      setBatchState(null);
      setResult(null);
      setApplied(null);
      setLoading(true);
      try {
        const { jobs, title } = await buildComplexInfoJobs(
          String(values.region_scope ?? ""),
          String(values.kapt_code ?? "ALL"),
        );
        if (jobs.length === 0) {
          setBatchError(
            values.kapt_code === "MISSING"
              ? "선택한 지역은 모든 단지의 기본정보를 이미 수집했습니다."
              : "선택한 지역에 수집된 단지가 없습니다. 먼저 단지목록을 수집하세요.",
          );
          return;
        }
        if (jobs.length > MAX_BATCH_JOBS) {
          setBatchError(
            `선택한 조합이 ${jobs.length}건으로 너무 많습니다 (최대 ${MAX_BATCH_JOBS}건). 지역을 좁혀주세요.`,
          );
          return;
        }
        if (jobs.length > 1) {
          await runBatchPreview(tab, jobs, title);
          return;
        }
        const res = await collectCall(tab, jobs[0].params);
        setResult(res);
      } finally {
        setLoading(false);
      }
      return;
    }

    setBatchState(null);
    setLoading(true);
    setResult(null);
    setApplied(null);
    try {
      const res = await collectCall(tab, buildParams());
      setResult(res);
    } finally {
      setLoading(false);
    }
  };

  const applyDb = async () => {
    if (!result) return;
    setConfirm(false);
    setApplying(true);
    try {
      const res = await collectApply(result.jobId);
      setApplied(res);
    } finally {
      setApplying(false);
    }
  };

  const regionJobsPreview =
    tab === "sale" || tab === "rent"
      ? buildSaleRentJobs(
          String(values.lawd_cd ?? ""),
          String(values.deal_ymd_from ?? ""),
          String(values.deal_ymd_to ?? ""),
        )
      : tab === "complex_list"
        ? buildComplexListJobs(String(values.sigungu_code ?? ""))
        : tab === "rematch"
          ? buildRematchJobs(
              String(values.sigungu_code ?? ""),
              String(values.target ?? "both"),
            )
          : null;
  const isComplexInfoAll =
    tab === "complex_info" &&
    (values.kapt_code === "ALL" || values.kapt_code === "MISSING");
  const isBatchMode =
    (regionJobsPreview?.jobs.length ?? 0) > 1 || isComplexInfoAll;
  const overCap = (regionJobsPreview?.jobs.length ?? 0) > MAX_BATCH_JOBS;

  return (
    <AdminShell title="데이터 수집" description="외부 공공데이터 API를 실제로 호출하고 검증 후 데이터베이스에 반영합니다.">
      <div className="mb-2.5 grid grid-cols-2 gap-2 md:grid-cols-3 lg:grid-cols-5">
        {ALL_KINDS.map((kind) => (
          <button
            key={kind}
            type="button"
            onClick={() => switchTab(kind)}
            className={clsx(
              "flex items-center gap-2.5 rounded-lg border px-3.5 py-3 text-left",
              tab === kind
                ? "border-[#3e6088] bg-[#182333] text-[#e3e9f2] shadow-[inset_0_-2px_0_#60a5fa]"
                : "border-border-1 bg-surface-4 text-[#788497]",
            )}
          >
            <i
              className="size-[10px] rounded-full"
              style={{ background: JOB_KIND_META[kind].color }}
            />
            <span className="flex-1 text-[12px] font-semibold">
              {JOB_KIND_META[kind].label}
            </span>
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-2.5 xl:grid-cols-[minmax(400px,0.9fr)_minmax(470px,1.1fr)]">
        <AdminPanel className="flex min-h-[462px] flex-col">
          <AdminPanelHead
            eyebrow="COLLECTION CONFIGURATION"
            title={`${JOB_KIND_META[tab].label} 수집 설정`}
          />
          <div className="flex flex-1 flex-col p-[18px]">
            <span className="mb-2 block text-[10px] font-semibold tracking-wide text-[#687487]">
              요청 파라미터
            </span>
            <div className="grid grid-cols-1 gap-[14px] sm:grid-cols-2">
              {FIELDS[tab].map((field) => (
                <label
                  key={field.key}
                  className={clsx(
                    "text-[10px] text-[#687487]",
                    (field.type === "region" || field.type === "complex") &&
                      "sm:col-span-2",
                  )}
                >
                  {field.label}
                  {field.type === "checkbox" ? (
                    <div className="mt-1.5">
                      <input
                        type="checkbox"
                        checked={Boolean(values[field.key])}
                        onChange={(e) => setField(field.key, e.target.checked)}
                        className="size-3.5"
                      />
                    </div>
                  ) : field.type === "region" ? (
                    <div className="mt-1.5">
                      <RegionPicker
                        value={String(values[field.key] ?? "")}
                        onChange={(code) => {
                          setField(field.key, code);
                          if (
                            tab === "complex_info" &&
                            field.key === "region_scope"
                          )
                            setField("kapt_code", "ALL");
                        }}
                      />
                    </div>
                  ) : field.type === "complex" ? (
                    <div className="mt-1.5">
                      <ComplexPicker
                        regionValue={String(values.region_scope ?? "")}
                        value={String(values[field.key] ?? "ALL")}
                        onChange={(v) => setField(field.key, v)}
                      />
                    </div>
                  ) : field.type === "select" ? (
                    <select
                      value={String(values[field.key] ?? "")}
                      onChange={(e) => setField(field.key, e.target.value)}
                      className={clsx("mt-1.5", SELECT_CLASS)}
                    >
                      {field.options?.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type={field.type}
                      value={String(values[field.key] ?? "")}
                      onChange={(e) =>
                        setField(
                          field.key,
                          field.type === "number"
                            ? Number(e.target.value)
                            : e.target.value,
                        )
                      }
                      className="mt-1.5 h-8 w-full rounded border border-border-4 bg-surface-3 px-2 text-[11px] text-[#a0aabc] outline-none"
                    />
                  )}
                </label>
              ))}
            </div>
            <div className="mt-3.5 flex gap-2 rounded border border-[#2b3542] bg-[#111720] p-2.5 text-[#8b96a7]">
              <AdminIcon name="alert" size={18} />
              <p className="text-[10px] leading-relaxed">
                {overCap
                  ? `선택한 조합이 ${regionJobsPreview?.jobs.length}건으로 너무 많습니다 (최대 ${MAX_BATCH_JOBS}건). 지역이나 기간을 좁혀주세요.`
                  : tab === "rematch"
                    ? '외부 API를 호출하지 않고, 이미 저장된 거래 중 단지와 연결되지 않은 것만 DB 안에서 다시 매칭해 봅니다. 기존에 연결된 거래는 건드리지 않습니다. 결과를 확인한 뒤 "데이터베이스 반영"을 눌러야 저장됩니다.'
                    : isComplexInfoAll
                      ? values.kapt_code === "MISSING"
                        ? '선택한 지역에서 단지 기본정보를 아직 수집하지 못한 단지만 순서대로 호출해 미리보기만 진행합니다. 결과를 확인한 뒤 "데이터베이스 반영"을 눌러야 저장됩니다.'
                        : '선택한 지역에 수집된 단지 전체를 순서대로 호출해 미리보기만 진행합니다. 결과를 확인한 뒤 "데이터베이스 반영"을 눌러야 저장됩니다.'
                      : isBatchMode
                        ? `실제 API를 총 ${regionJobsPreview?.jobs.length}건 순서대로 호출해 미리보기만 진행합니다. 결과를 확인한 뒤 "데이터베이스 반영"을 눌러야 저장됩니다.`
                        : '이 버튼은 외부 API를 실제로 호출합니다. 호출 결과는 검증만 하고, DB에는 "데이터베이스 반영"을 눌러야 저장됩니다.'}
              </p>
            </div>
            <button
              type="button"
              disabled={loading || overCap}
              onClick={callApi}
              className="mt-auto flex h-[41px] w-full items-center justify-center gap-1.5 rounded-md bg-[#2867ad] text-[12px] text-white hover:bg-[#3378c4] disabled:opacity-55"
            >
              {loading ? (
                <span className="size-3.5 animate-spin rounded-full border-[1.5px] border-white/30 border-t-white" />
              ) : (
                <AdminIcon name="download" size={18} />
              )}
              {loading
                ? batchState
                  ? "일괄 미리보기 진행 중..."
                  : "API 응답 대기 중..."
                : "미리보기 시작"}
            </button>
          </div>
        </AdminPanel>

        {batchError ? (
          <AdminPanel className="min-h-[462px] overflow-hidden">
            <AdminPanelHead
              eyebrow="RESPONSE PREVIEW"
              title="수집 결과 미리보기"
            />
            <div className="p-[18px]">
              <div className="flex items-center gap-2.5 rounded-md border border-[#66303a] bg-[#321b22] p-2.5 text-accent-red">
                <AdminIcon name="alert" />
                <p>
                  <strong className="block text-[12px]">
                    수집할 수 없습니다
                  </strong>
                  <span className="mt-1 block text-[10px] text-[#aa6670]">
                    {batchError}
                  </span>
                </p>
              </div>
            </div>
          </AdminPanel>
        ) : batchState ? (
          <BatchResult
            batchState={batchState}
            loading={loading}
            applying={batchApplying}
            stopRequested={stopRequested}
            onStop={() => {
              batchStopRef.current = true;
              setStopRequested(true);
            }}
            onApply={() => setBatchConfirm(true)}
            onRetryFailed={() => void retryFailedItems()}
          />
        ) : (
          <CollectionResult
            kind={tab}
            loading={loading}
            result={result}
            applied={applied}
            applying={applying}
            jsonOpen={jsonOpen}
            setJsonOpen={setJsonOpen}
            onApply={() => setConfirm(true)}
          />
        )}
      </div>

      {confirm && result && (
        <ConfirmModal
          close={() => setConfirm(false)}
          apply={applyDb}
          previewCount={result.previewCount}
          applying={applying}
        />
      )}
      {batchConfirm && batchState && (
        <ConfirmModal
          close={() => setBatchConfirm(false)}
          apply={() => {
            setBatchConfirm(false);
            void runBatchApply();
          }}
          previewCount={batchState.items.reduce(
            (sum, it) =>
              sum + (it.state === "previewed" ? (it.previewCount ?? 0) : 0),
            0,
          )}
          applying={batchApplying}
        />
      )}
    </AdminShell>
  );
}

function BatchResult({
  batchState,
  loading,
  applying,
  stopRequested,
  onStop,
  onApply,
  onRetryFailed,
}: {
  batchState: BatchState;
  loading: boolean;
  applying: boolean;
  stopRequested: boolean;
  onStop: () => void;
  onApply: () => void;
  onRetryFailed: () => void;
}) {
  const done = batchState.items.filter(
    (it) => it.state !== "pending" && it.state !== "running",
  ).length;
  const previewedCount = batchState.items.filter(
    (it) => it.state === "previewed",
  ).length;
  const successCount = batchState.items.filter(
    (it) => it.state === "success",
  ).length;
  const failedCount = batchState.items.filter(
    (it) => it.state === "failed",
  ).length;
  const totalApplied = batchState.items.reduce(
    (sum, it) => sum + (it.added ?? 0) + (it.updated ?? 0),
    0,
  );

  return (
    <AdminPanel className="min-h-[462px] overflow-hidden">
      <AdminPanelHead
        eyebrow="BATCH COLLECTION"
        title={`${batchState.title} 미리보기 (${done}/${batchState.items.length})`}
        right={
          loading || applying ? (
            <button
              type="button"
              onClick={onStop}
              disabled={stopRequested}
              className="text-[10px] text-accent-red disabled:text-[#7a3a41] disabled:cursor-not-allowed"
            >
              {stopRequested ? "중단 요청됨 · 진행 중인 건 종료 대기" : "중단"}
            </button>
          ) : undefined
        }
      />
      <div className="scroll-hover max-h-[399px] overflow-auto p-[18px]">
        <div className="mb-3 grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
          <div className="rounded border border-border-1 p-2">
            <strong className="block text-[16px] text-text-primary">
              {done}/{batchState.items.length}
            </strong>
            <span className="text-[9px] text-[#667286]">진행</span>
          </div>
          <div className="rounded border border-border-1 p-2">
            <strong className="block text-[16px] text-accent-blue">
              {previewedCount}
            </strong>
            <span className="text-[9px] text-[#667286]">저장 대기</span>
          </div>
          <div className="rounded border border-border-1 p-2">
            <strong className="block text-[16px] text-accent-red">
              {failedCount}
            </strong>
            <span className="text-[9px] text-[#667286]">실패</span>
          </div>
          <div className="rounded border border-border-1 p-2">
            <strong className="block text-[16px] text-[#34d399]">
              {successCount}
            </strong>
            <span className="text-[9px] text-[#667286]">
              반영 완료 ({totalApplied.toLocaleString()}건)
            </span>
          </div>
        </div>
        <ul className="space-y-1">
          {batchState.items.map((it) => (
            <li
              key={it.key}
              className="rounded border border-border-1 px-2.5 py-1.5 text-[11px]"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="flex min-w-0 items-center gap-7">
                  <span className="shrink-0 text-[#a0aabc]">{it.label}</span>
                  {it.state === "previewed" && it.warning && (
                    <span className="truncate text-[#d6a24a]">
                      ⚠ {it.warning}
                    </span>
                  )}
                </div>
                {it.state === "pending" && (
                  <span className="shrink-0 text-[#596476]">
                    {stopRequested ? "건너뜀 예정" : "대기"}
                  </span>
                )}
                {it.state === "running" && (
                  <span className="shrink-0 text-accent-blue">호출 중...</span>
                )}
                {it.state === "previewed" && (
                  <span className="shrink-0 text-accent-blue">
                    미리보기 완료 ({it.previewCount ?? 0}건)
                    {it.reused && " · 재사용된 미리보기"}
                  </span>
                )}
                {it.state === "applying" && (
                  <span className="shrink-0 text-accent-blue">반영 중...</span>
                )}
                {it.state === "success" && (
                  <span className="shrink-0 text-[#34d399]">
                    {batchState.kind === "complex_info"
                      ? `단지 등록 ${it.added ?? 0} · 정보 반영 ${it.updated ?? 0}`
                      : batchState.kind === "rematch"
                        ? `재매칭 ${it.updated ?? 0}건${
                            (it.updated ?? 0) === 0 && (it.previewCount ?? 0) > 0
                              ? " (미리보기 이후 다른 작업에서 이미 연결됨)"
                              : ""
                          }`
                        : `신규 저장 ${it.added ?? 0} · 중복 확인 ${it.updated ?? 0}`}
                  </span>
                )}
                {it.state === "failed" && (
                  <span className="shrink-0 text-accent-red">
                    {it.error ?? "실패"}
                  </span>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
      {!loading && !applying && (failedCount > 0 || previewedCount > 0) && (
        <div className="flex justify-end gap-1.5 border-t border-border-1 p-[18px] pt-3.5">
          {failedCount > 0 && (
            <button
              type="button"
              onClick={onRetryFailed}
              className="flex h-[38px] items-center gap-1.5 rounded-md border border-border-4 bg-surface-3 px-3.5 text-[11px] text-[#a0aabc]"
            >
              <AdminIcon name="refresh" size={17} />
              {`실패 ${failedCount}건 재시도`}
            </button>
          )}
          {previewedCount > 0 && (
            <button
              type="button"
              disabled={applying}
              onClick={onApply}
              className="flex h-[38px] items-center gap-1.5 rounded-md bg-[#2867ad] px-3.5 text-[11px] text-white disabled:opacity-55"
            >
              <AdminIcon name="database" size={17} />
              {applying
                ? "반영 중..."
                : `미리보기 통과 ${previewedCount}건 데이터베이스 반영`}
            </button>
          )}
        </div>
      )}
    </AdminPanel>
  );
}

function CollectionResult({
  kind,
  loading,
  result,
  applied,
  applying,
  jsonOpen,
  setJsonOpen,
  onApply,
}: {
  kind: LaunchableKind;
  loading: boolean;
  result: CollectCallResponse | null;
  applied: CollectApplyResponse | null;
  applying: boolean;
  jsonOpen: boolean;
  setJsonOpen: (v: boolean) => void;
  onApply: () => void;
}) {
  return (
    <AdminPanel className="min-h-[462px] overflow-hidden">
      <AdminPanelHead
        eyebrow="RESPONSE PREVIEW"
        title="수집 결과 미리보기"
        right={
          result ? (
            <span className="flex items-center gap-1.5">
              {result.reused && (
                <span className="rounded-full border border-[#2c705d] bg-[#16382f] px-1.5 py-0.5 text-[9px] text-[#34d399]">
                  재사용된 미리보기
                </span>
              )}
              <span className="text-[10px] text-[#34d399]">
                HTTP {result.httpStatus ?? "-"}
              </span>
            </span>
          ) : undefined
        }
      />

      {!loading && !result && (
        <div className="flex h-[399px] flex-col items-center justify-center text-center text-[#5e697b]">
          <div className="mb-3.5 grid size-[58px] place-items-center rounded-[10px] border border-[#2d3744] bg-[#111721] text-[#546174]">
            <AdminIcon name="code" size={28} />
          </div>
          <strong className="text-[13px] text-[#8a95a6]">
            API 응답 대기 중
          </strong>
          <p className="mt-1.5 text-[11px] leading-[1.7]">
            요청 파라미터를 입력하고 API 호출 버튼을 누르면
            <br />
            응답 데이터 검증 결과가 표시됩니다.
          </p>
        </div>
      )}

      {loading && (
        <div className="flex h-[399px] flex-col items-center justify-center text-center text-[#5e697b]">
          <span className="mb-[18px] size-[34px] animate-spin rounded-full border-2 border-[#29394c] border-t-accent-blue" />
          <strong className="text-[13px] text-[#8a95a6]">
            데이터를 처리하고 있습니다
          </strong>
          <p className="mt-1.5 text-[11px] leading-[1.7]">
            API 응답 수신 및 스키마 검증 중
          </p>
        </div>
      )}

      {!loading && result && (
        <div className="p-[18px]">
          {result.state === "failed" ? (
            <div className="flex items-start gap-2.5 rounded-md border border-[#66303a] bg-[#321b22] p-2.5 text-accent-red">
              <AdminIcon name="alert" />
              <p>
                <strong className="block text-[12px]">
                  {result.errorTitle ?? "수집 실패"}
                </strong>
                {result.errorDetail && (
                  <span className="mt-1 block whitespace-pre-line text-[10px] leading-[1.6] text-[#aa6670]">
                    {result.errorDetail}
                  </span>
                )}
              </p>
            </div>
          ) : (
            <>
              {result.errorTitle && (
                <div className="mb-3 flex items-start gap-2.5 rounded-md border border-[#5a4a24] bg-[#2f2614] p-2.5 text-[#d6a24a]">
                  <AdminIcon name="alert" />
                  <p>
                    <strong className="block text-[12px]">
                      {result.errorTitle}
                    </strong>
                    {result.errorDetail && (
                      <span className="mt-1 block whitespace-pre-line text-[10px] leading-[1.6] text-[#c2a06a]">
                        {result.errorDetail}
                      </span>
                    )}
                  </p>
                </div>
              )}
              {applied && (
                <div className="mb-3 flex items-center gap-2.5 rounded-md border border-[#24584b] bg-[#15312b] p-2.5 text-[#34d399]">
                  <AdminIcon name="check" />
                  <p>
                    <strong className="block text-[12px]">
                      데이터베이스 반영 완료
                    </strong>
                    <span className="mt-1 block text-[10px] text-[#6ea99a]">
                      {kind === "rematch" ? (
                        <>
                          재매칭 {applied.updatedCount.toLocaleString()}건
                          {applied.updatedCount === 0 && result.previewCount > 0 && (
                            <> (미리보기 이후 다른 작업에서 이미 연결됨)</>
                          )}
                        </>
                      ) : (
                        <>
                          {kind === "complex_info" ? "단지 등록" : "신규 저장"}{" "}
                          {applied.addedCount.toLocaleString()}건 ·{" "}
                          {kind === "complex_info" ? "정보 반영" : "중복 확인"}{" "}
                          {applied.updatedCount.toLocaleString()}건 · 실패{" "}
                          {applied.failedCount.toLocaleString()}건
                        </>
                      )}
                    </span>
                  </p>
                </div>
              )}
              <div className="flex items-center gap-2.5">
                <span className="grid size-[43px] place-items-center rounded-full border border-[#2c705d] bg-[#16382f] text-[#34d399]">
                  <AdminIcon name="check" size={24} />
                </span>
                <p className="flex-1">
                  <strong className="block text-[13px] text-text-primary">
                    API 응답 및 검증 성공
                  </strong>
                  <small className="mt-1 block text-[10px] text-[#6a7689]">
                    파싱에 성공한 데이터만 DB 반영 대상입니다.
                    {result.reused &&
                      " 외부 API를 다시 호출하지 않고 기존 미리보기를 재사용했습니다."}
                  </small>
                </p>
              </div>
              <div className="my-4 grid grid-cols-3 rounded-md border border-border-1">
                <div className="p-[14px]">
                  <span className="block text-[10px] text-[#667286]">
                    응답 데이터
                  </span>
                  <strong className="mt-1.5 block text-[19px] font-semibold text-text-primary">
                    {result.requestedCount?.toLocaleString() ?? "-"}
                  </strong>
                  <small className="mt-0.5 block text-[9px] uppercase text-[#596476]">
                    records
                  </small>
                </div>
                <div className="border-l border-border-1 p-[14px]">
                  <span className="block text-[10px] text-[#667286]">
                    반영 대상
                  </span>
                  <strong className="mt-1.5 block text-[19px] font-semibold text-[#34d399]">
                    {result.previewCount.toLocaleString()}
                  </strong>
                  <small className="mt-0.5 block text-[9px] uppercase text-[#596476]">
                    parsed
                  </small>
                </div>
                <div className="border-l border-border-1 p-[14px]">
                  <span className="block text-[10px] text-[#667286]">
                    제외됨
                  </span>
                  <strong className="mt-1.5 block text-[19px] font-semibold text-text-primary">
                    {result.failedCount.toLocaleString()}
                  </strong>
                  <small className="mt-0.5 block text-[9px] uppercase text-[#596476]">
                    excluded
                  </small>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setJsonOpen(!jsonOpen)}
                className="flex h-[41px] w-full items-center justify-between rounded-md border border-[#2b3542] bg-[#111720] px-2.5 text-[11px] text-[#8792a3]"
              >
                <span className="flex items-center gap-1.5">
                  <AdminIcon name="code" size={17} /> 파싱된 샘플 데이터 (최대
                  5건)
                </span>
                <b className="font-medium text-[#6da5e9]">
                  {jsonOpen ? "접기" : "펼치기"}
                </b>
              </button>
              {jsonOpen && (
                <pre className="scroll-hover mt-1.5 max-h-[254px] overflow-auto rounded-md border border-[#28313d] bg-[#0b1017] p-[16px] font-mono text-[10px] leading-[1.65] text-[#8eb9e8]">
                  <code>{JSON.stringify(result.samplePreview, null, 2)}</code>
                </pre>
              )}
              <div className="mt-3.5 flex justify-end gap-1.5 border-t border-border-1 pt-3.5">
                <button
                  type="button"
                  disabled={Boolean(applied) || result.previewCount === 0}
                  onClick={onApply}
                  className="flex h-[38px] items-center gap-1.5 rounded-md bg-[#2867ad] px-3.5 text-[11px] text-white disabled:opacity-55"
                >
                  <AdminIcon name="database" size={17} />
                  {applying
                    ? "반영 중..."
                    : applied
                      ? "DB 반영 완료"
                      : "데이터베이스 반영"}
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </AdminPanel>
  );
}
