import { useState } from "react";
import type { ReactNode } from "react";
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, CardHeader } from "../ui/Card";
import { LegendToggle } from "../ui/PillTabs";

export type AvgPoint = { x: number; y: number; label: string };
export type ActualPoint = { x: number; y: number; date: string };

function formatEok(value: number) {
  return `${Math.round(value / 10000)}억`;
}

function formatEokFull(value: number) {
  const eok = Math.floor(value / 10000);
  const man = Math.round(value % 10000);
  if (eok === 0) return `${man.toLocaleString()}만`;
  if (man === 0) return `${eok}억`;
  return `${eok}억 ${man.toLocaleString()}만`;
}

const DAY_MS = 24 * 60 * 60 * 1000;

function formatAxisDate(ts: number, fine: boolean) {
  const d = new Date(ts);
  return fine
    ? `${String(d.getMonth() + 1).padStart(2, "0")}.${String(d.getDate()).padStart(2, "0")}`
    : `${String(d.getFullYear() % 100).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function TrendTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: {
    dataKey?: string;
    value?: number;
    color?: string;
    payload?: AvgPoint | ActualPoint;
  }[];
}) {
  const avgEntries =
    payload?.filter((p) => p.payload && "label" in p.payload) ?? [];
  if (!active || !avgEntries.length) return null;
  return (
    <div className="rounded-md border border-[#3a4656] bg-[#10161ff0] p-2.5 text-[11px] shadow-xl">
      {avgEntries.map((p, i) => {
        const point = p.payload as AvgPoint;
        return (
          <div
            key={i}
            className="flex items-center justify-between gap-4 py-0.5"
          >
            <span className="flex items-center gap-1 text-text-secondary">
              <span
                className="size-1.5 rounded-full"
                style={{ backgroundColor: p.color }}
              />
              {`평균 (${point.label})`}
            </span>
            <span className="font-bold text-text-primary">
              {formatEokFull(Number(p.value))}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function SaleTrendChart({
  title,
  eyebrow = "MONTHLY TREND",
  avgData,
  actualData,
  color = "#60a5fa",
  actualColor = "#fca5a5",
  fine,
  valueFormatter = formatEok,
  right,
}: {
  title: string;
  eyebrow?: string;
  avgData: AvgPoint[];
  actualData: ActualPoint[];
  color?: string;
  actualColor?: string;
  fine: boolean;
  valueFormatter?: (value: number) => string;
  right?: ReactNode;
}) {
  const [visible, setVisible] = useState({ avg: true, actual: true });

  // 거래량이 1건뿐이면 평균(월 시작일)과 실거래(거래일)의 x좌표가 달라
  // 그래프 양 끝에 따로 찍힌다. 비교할 추이가 없는 경우이므로 같은 x에
  // 모아 중앙에 함께 보여준다.
  const isSinglePoint = actualData.length <= 1 && avgData.length <= 1 && actualData.length + avgData.length > 0;
  const centerX = isSinglePoint ? actualData[0]?.x ?? avgData[0]?.x : undefined;
  const chartAvgData = centerX != null ? avgData.map((p) => ({ ...p, x: centerX })) : avgData;
  const chartActualData = centerX != null ? actualData.map((p) => ({ ...p, x: centerX })) : actualData;

  return (
    <Card className="flex flex-col">
      <CardHeader eyebrow={eyebrow} title={title} right={right} />
      <div className="flex items-center gap-1.5 px-4 py-2.5">
        <LegendToggle
          color={color}
          label="평균"
          active={visible.avg}
          onToggle={() => setVisible((v) => ({ ...v, avg: !v.avg }))}
        />
        <LegendToggle
          color={actualColor}
          label="실거래가"
          active={visible.actual}
          onToggle={() => setVisible((v) => ({ ...v, actual: !v.actual }))}
        />
      </div>
      <div className="h-[270px] w-full px-4 pb-3 pt-3">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="#222a35" vertical={false} />
            <XAxis
              dataKey="x"
              type="number"
              domain={centerX != null ? [centerX - DAY_MS, centerX + DAY_MS] : ["dataMin", "dataMax"]}
              ticks={centerX != null ? [centerX] : undefined}
              tickFormatter={(ts) => formatAxisDate(Number(ts), fine)}
              tick={{ fill: "#647084", fontSize: 11 }}
              axisLine={{ stroke: "#293441" }}
              tickLine={false}
            />
            <YAxis
              dataKey="y"
              tickFormatter={valueFormatter}
              tick={{ fill: "#647084", fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              width={36}
            />
            <Tooltip content={<TrendTooltip />} />
            {visible.avg && (
              <Line
                data={chartAvgData}
                type="monotone"
                dataKey="y"
                stroke={color}
                strokeWidth={2}
                dot={isSinglePoint ? { r: 4, fill: color, strokeWidth: 0 } : false}
                isAnimationActive={false}
              />
            )}
            {visible.actual && (
              <Scatter
                data={chartActualData}
                dataKey="y"
                fill={actualColor}
                fillOpacity={0.4}
                isAnimationActive={false}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}
