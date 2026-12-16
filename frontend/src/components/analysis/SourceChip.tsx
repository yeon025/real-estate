export function SourceChip({ id, onClick }: { id: string; onClick: (id: string) => void }) {
  return (
    <button
      type="button"
      onClick={() => onClick(id)}
      className="ml-1 rounded border border-[#2b3a4d] bg-[#182230] px-1.5 py-px align-baseline text-[10px] font-medium text-[#8fc1ff] hover:border-accent-blue"
    >
      {id}
    </button>
  )
}
