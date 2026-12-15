import { useEffect, useState } from "react";
import bellIcon from "../../assets/icons/bell.svg";
import { getAdminProfile, getDatasets } from "../api/adminApi";
import { formatDateTime } from "../format";
import { HeaderShell } from "../../components/layout/HeaderShell";

export function AdminHeader({
  title,
  description,
}: {
  title: string;
  description: string;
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
      className="px-6"
      left={
        <div>
          <h1 className="text-[14px] font-semibold text-text-primary">
            {title}
          </h1>
          <p className="mt-1.5 text-[11px] text-[#6e7a8d]">{description}</p>
        </div>
      }
      right={
        <>
          <div className="flex items-center gap-2 border-r border-border-1 pr-5">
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
          <button type="button" aria-label="알림">
            <img src={bellIcon} alt="" className="size-[18px]" />
          </button>
          <span className="text-[12px] font-bold text-text-primary">
            {name}
          </span>
        </>
      }
    />
  );
}
