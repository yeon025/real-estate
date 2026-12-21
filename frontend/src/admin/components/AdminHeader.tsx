import { useEffect, useState } from "react";
import bellIcon from "../../assets/icons/bell.svg";
import { getAdminProfile, getDatasets } from "../api/adminApi";
import { formatDateTime } from "../format";
import { HeaderShell } from "../../components/layout/HeaderShell";

export function AdminHeader({
  title,
  description,
  onMenuClick,
}: {
  title: string;
  description: string;
  onMenuClick?: () => void;
}) {
  const [lastSync, setLastSync] = useState<string | null>(null);
  const [name, setName] = useState("");

  useEffect(() => {
    getAdminProfile().then((profile) => setName(profile.name));
    getDatasets().then((datasets) => {
      const timestamps = [
        datasets.sale.lastCollectedAt,
        datasets.rent.lastCollectedAt,
        datasets.complex.lastCollectedAt,
      ].filter((t): t is string => t != null);
      setLastSync(timestamps.length ? timestamps.sort().at(-1)! : null);
    });
  }, []);

  return (
    <HeaderShell
      className="px-4 md:px-6"
      left={
        <>
          <button
            type="button"
            onClick={onMenuClick}
            aria-label="메뉴 열기"
            className="-ml-1.5 flex size-10 shrink-0 items-center justify-center rounded-md text-text-secondary hover:bg-surface-3 md:hidden"
          >
            <svg width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
              <path d="M3 5.5H17M3 10H17M3 14.5H17" />
            </svg>
          </button>
          <div className="min-w-0">
            <h1 className="truncate text-[14px] font-semibold text-text-primary">
              {title}
            </h1>
            <p className="mt-1.5 truncate text-[11px] text-[#6e7a8d]">{description}</p>
          </div>
        </>
      }
      right={
        <>
          <div className="hidden items-center gap-2 border-r border-border-1 pr-5 md:flex">
            <span className="size-1.5 rounded-full bg-[#34d399] shadow-[0_0_0_3px_rgba(52,211,153,0.1)]" />
            <div>
              <small className="block text-[10px] tracking-[0.8px] text-[#596477]">
                LAST DATA SYNC
              </small>
              <strong className="mt-0.5 block text-[12px] font-medium text-[#a0aaba]">
                {formatDateTime(lastSync)}
              </strong>
            </div>
          </div>
          <button type="button" aria-label="알림" className="flex size-10 items-center justify-center">
            <img src={bellIcon} alt="" className="size-[18px]" />
          </button>
          <span className="hidden text-[12px] font-bold text-text-primary sm:inline">
            {name}
          </span>
        </>
      }
    />
  );
}
