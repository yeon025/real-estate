import { useEffect, useRef, useState, type ReactNode } from "react";
import { AdminSidebar } from "./AdminSidebar";
import { AdminHeader } from "./AdminHeader";

// 헤더를 고정하지 않는다 - 헤더와 <main>을 같은 overflow-y-auto 영역 안에 두어서,
// 스크롤하면 헤더도 콘텐츠와 함께 같이 스크롤되어 사라지게 한다.
// (사이드바는 position: fixed라서 이 스크롤과 무관하게 항상 그대로 보인다.)
// <main>만 10% 확대한다. transform이 걸린 조상 안에 헤더를 두면 fixed 기준점이
// 뷰포트가 아니라 그 조상으로 바뀌어버리기 때문에 헤더는 확대 대상에서 제외한다.
// transform은 레이아웃 크기를 그대로 두고 화면에만 확대해서 그리므로, 실제 콘텐츠
// 높이(naturalHeight)를 측정해 바깥 박스 높이를 확대된 만큼 다시 맞춰줘야 스크롤이 잘리지 않는다.
// 모바일(md 미만)에서는 확대하지 않는다. 좁은 화면에서 확대하면 오히려 읽을 공간이 줄어든다.
const DESKTOP_SCALE = 1.1;
const DESKTOP_QUERY = "(min-width: 768px)";

function useContentScale() {
  const [desktop, setDesktop] = useState(() => window.matchMedia(DESKTOP_QUERY).matches);
  useEffect(() => {
    const mq = window.matchMedia(DESKTOP_QUERY);
    const onChange = () => setDesktop(mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  return desktop ? DESKTOP_SCALE : 1;
}

export function AdminShell({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  const scaledRef = useRef<HTMLDivElement>(null);
  const [naturalHeight, setNaturalHeight] = useState(0);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const scale = useContentScale();

  useEffect(() => {
    const el = scaledRef.current;
    if (!el) return;
    const observer = new ResizeObserver(([entry]) => setNaturalHeight(entry.contentRect.height));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div className="h-dvh overflow-x-clip bg-surface-0 text-[15px] text-text-primary">
      {drawerOpen && (
        <div className="fixed inset-0 z-30 bg-black/55 md:hidden" onClick={() => setDrawerOpen(false)} aria-hidden="true" />
      )}
      {/* md 미만: 왼쪽에서 밀려 나오는 드로어 / md 이상: 기존처럼 고정 사이드바 */}
      <div
        onClick={(e) => {
          if ((e.target as HTMLElement).closest("a, [data-close-drawer]")) setDrawerOpen(false);
        }}
      >
        <AdminSidebar open={drawerOpen} />
      </div>
      <div className="scroll-hover h-dvh overflow-x-clip overflow-y-auto md:ml-[244px]">
        <AdminHeader title={title} description={description} onMenuClick={() => setDrawerOpen(true)} />
        <div style={{ height: naturalHeight ? naturalHeight * scale : undefined }}>
          <main
            ref={scaledRef}
            style={{ transform: scale === 1 ? undefined : `scale(${scale})`, transformOrigin: "top center", width: `${100 / scale}%` }}
            className="mx-auto max-w-[1320px] px-4 pb-[47px] pt-5 md:px-[30px]"
          >
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}
