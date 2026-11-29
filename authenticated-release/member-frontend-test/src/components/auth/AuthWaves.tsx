import { useId } from "react";

export default function AuthWaves({ className }: { className: string }) {
  const id = useId();
  return (
    <svg
      className={className}
      viewBox="0 0 1440 300"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={id} x1="0" x2="1">
          <stop offset="0" stopColor="#8199ba" stopOpacity=".18" />
          <stop offset=".3" stopColor="#d7b85b" stopOpacity=".28" />
          <stop offset=".55" stopColor="#e7bf4a" />
          <stop offset=".75" stopColor="#d7b85b" stopOpacity=".6" />
          <stop offset="1" stopColor="#8199ba" stopOpacity=".12" />
        </linearGradient>
      </defs>
      {Array.from({ length: 22 }, (_, i) => (
        <path
          key={i}
          d={`M -40 ${100 + i * 4} C 210 ${-35 + i * 7}, 340 ${355 - i * 4}, 650 ${170 - i * 2.5} S 1140 ${65 + i * 3}, 1480 ${55 + i * 4}`}
          fill="none"
          stroke={`url(#${id})`}
          strokeWidth={i === 11 ? 1.8 : 0.8}
          opacity={0.45 + i * 0.018}
        />
      ))}
    </svg>
  );
}
