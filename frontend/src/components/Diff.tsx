interface DiffProps {
  patch: string;
}

/**
 * Renders a unified-diff string with green "+" additions and red "-" deletions,
 * matching the reference dashboard's <pre> diff styling.
 */
export default function Diff({ patch }: DiffProps) {
  const lines = patch.split("\n");
  return (
    <pre>
      {lines.map((line, i) => {
        const isAdd = line.startsWith("+") && !line.startsWith("+++");
        const isDel = line.startsWith("-") && !line.startsWith("---");
        const cls = isAdd ? "add" : isDel ? "del" : undefined;
        return (
          <span key={i} className={cls}>
            {line}
            {i < lines.length - 1 ? "\n" : ""}
          </span>
        );
      })}
    </pre>
  );
}
