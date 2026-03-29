import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { asPercent } from "../../utils/format";

export interface WheelEntry {
  id: number;
  name: string;
  probability: number;
  color: string;
}

interface SpinningWheelProps {
  entries: WheelEntry[];
  winnerId: number | null;
  onSpinComplete: () => void;
  skipEnabled: boolean;
}

interface Segment extends WheelEntry {
  startAngle: number;
  endAngle: number;
  centerAngle: number;
}

const WHEEL_SIZE = 380;
const RADIUS = 160;

function polarToCartesian(centerX: number, centerY: number, radius: number, angleDeg: number): { x: number; y: number } {
  const angleRad = (angleDeg * Math.PI) / 180;
  return {
    x: centerX + radius * Math.cos(angleRad),
    y: centerY + radius * Math.sin(angleRad),
  };
}

function describeSlice(startAngle: number, endAngle: number): string {
  const start = polarToCartesian(WHEEL_SIZE / 2, WHEEL_SIZE / 2, RADIUS, endAngle);
  const end = polarToCartesian(WHEEL_SIZE / 2, WHEEL_SIZE / 2, RADIUS, startAngle);
  const largeArcFlag = endAngle - startAngle <= 180 ? 0 : 1;
  return `M ${WHEEL_SIZE / 2} ${WHEEL_SIZE / 2} L ${start.x} ${start.y} A ${RADIUS} ${RADIUS} 0 ${largeArcFlag} 0 ${end.x} ${end.y} Z`;
}

export function SpinningWheel({ entries, winnerId, onSpinComplete, skipEnabled }: SpinningWheelProps) {
  const [rotation, setRotation] = useState(0);
  const [isSpinning, setIsSpinning] = useState(false);
  const [resolvedWinner, setResolvedWinner] = useState<WheelEntry | null>(null);
  const frameRef = useRef<number | null>(null);
  const rotationRef = useRef(0);
  const finalRotationRef = useRef<number | null>(null);
  const spinningRef = useRef(false);
  const lastSpinTokenRef = useRef<string | null>(null);
  const completedSpinTokenRef = useRef<string | null>(null);

  const normalizedEntries = useMemo((): WheelEntry[] => {
    if (entries.length === 0) {
      return [];
    }
    const sanitized = entries.map((entry) => ({
      ...entry,
      probability: Number.isFinite(entry.probability) && entry.probability > 0 ? entry.probability : 0,
    }));
    const total = sanitized.reduce((sum, entry) => sum + entry.probability, 0);
    if (total <= 0) {
      const equalProbability = 1 / sanitized.length;
      return sanitized.map((entry) => ({ ...entry, probability: equalProbability }));
    }
    return sanitized.map((entry) => ({ ...entry, probability: entry.probability / total }));
  }, [entries]);

  const segments: Segment[] = useMemo(() => {
    const reduced = normalizedEntries.reduce(
      (accumulator, entry) => {
        const startProbability = accumulator.cumulativeProbability;
        const endProbability = startProbability + entry.probability;
        const segment: Segment = {
          ...entry,
          startAngle: startProbability * 360 - 90,
          endAngle: endProbability * 360 - 90,
          centerAngle: ((startProbability * 360 - 90) + (endProbability * 360 - 90)) / 2,
        };
        return {
          cumulativeProbability: endProbability,
          segments: [...accumulator.segments, segment],
        };
      },
      { cumulativeProbability: 0, segments: [] as Segment[] },
    );
    return reduced.segments;
  }, [normalizedEntries]);

  const targetRotation = useMemo(() => {
    if (winnerId === null) {
      return null;
    }
    const winnerSegment = segments.find((segment) => segment.id === winnerId);
    if (!winnerSegment) {
      return null;
    }
    const alignDelta = ((-90 - winnerSegment.centerAngle) % 360 + 360) % 360;
    const turns = 360 * 5;
    return turns + alignDelta;
  }, [segments, winnerId]);

  const spinToken = useMemo(() => {
    if (winnerId === null) {
      return null;
    }
    const entriesToken = normalizedEntries
      .map((entry) => `${entry.id}:${entry.probability.toFixed(6)}`)
      .join("|");
    return `${winnerId}|${entriesToken}`;
  }, [normalizedEntries, winnerId]);

  const displayWinner = useMemo(() => {
    if (resolvedWinner === null || winnerId === null || resolvedWinner.id !== winnerId) {
      return null;
    }
    return normalizedEntries.find((entry) => entry.id === resolvedWinner.id) ?? resolvedWinner;
  }, [normalizedEntries, resolvedWinner, winnerId]);

  const completeSpin = useCallback((token: string | null, winner: WheelEntry | null): void => {
    const completionKey = token ?? "__no_spin_token__";
    if (completedSpinTokenRef.current === completionKey) {
      return;
    }
    completedSpinTokenRef.current = completionKey;
    setResolvedWinner(winner);
    onSpinComplete();
  }, [onSpinComplete]);

  useEffect(() => {
    if (targetRotation === null || winnerId === null) {
      finalRotationRef.current = null;
      lastSpinTokenRef.current = null;
      return;
    }
    if (spinToken !== null && lastSpinTokenRef.current === spinToken) {
      return;
    }
    lastSpinTokenRef.current = spinToken;
    completedSpinTokenRef.current = null;
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    }
    const startRotation = rotationRef.current % 360;
    const finalRotation = startRotation + targetRotation;
    finalRotationRef.current = finalRotation;

    if (!skipEnabled) {
      rotationRef.current = finalRotation;
      setRotation(finalRotation);
      setIsSpinning(false);
      spinningRef.current = false;
      const winner = normalizedEntries.find((entry) => entry.id === winnerId) ?? null;
      completeSpin(spinToken, winner);
      return;
    }

    const startTime = performance.now();
    const durationMs = 4000;
    spinningRef.current = false;

    const animate = (timestamp: number): void => {
      if (!spinningRef.current) {
        spinningRef.current = true;
        setIsSpinning(true);
      }
      const elapsed = Math.min(1, (timestamp - startTime) / durationMs);
      const eased = 1 - Math.pow(1 - elapsed, 3);
      const nextRotation = startRotation + (finalRotation - startRotation) * eased;
      setRotation(nextRotation);
      rotationRef.current = nextRotation;

      if (elapsed < 1) {
        frameRef.current = requestAnimationFrame(animate);
      } else {
        setIsSpinning(false);
        spinningRef.current = false;
        const winner = normalizedEntries.find((entry) => entry.id === winnerId) ?? null;
        completeSpin(spinToken, winner);
      }
    };

    frameRef.current = requestAnimationFrame(animate);
    return () => {
      if (frameRef.current !== null) {
        cancelAnimationFrame(frameRef.current);
      }
    };
  }, [completeSpin, normalizedEntries, skipEnabled, spinToken, targetRotation, winnerId]);

  const skipToResult = (): void => {
    if (!skipEnabled || targetRotation === null || winnerId === null) {
      return;
    }
    if (frameRef.current !== null) {
      cancelAnimationFrame(frameRef.current);
      frameRef.current = null;
    }
    const next = finalRotationRef.current ?? (rotationRef.current + targetRotation);
    rotationRef.current = next;
    setRotation(next);
    setIsSpinning(false);
    spinningRef.current = false;
    const winner = normalizedEntries.find((entry) => entry.id === winnerId) ?? null;
    completeSpin(spinToken, winner);
  };

  return (
    <div className="flex flex-col items-center gap-3">
      <div className="relative w-full max-w-[420px]">
        <svg viewBox={`0 0 ${WHEEL_SIZE} ${WHEEL_SIZE}`} className="mx-auto w-full">
          <g transform={`rotate(${rotation} ${WHEEL_SIZE / 2} ${WHEEL_SIZE / 2})`}>
            {segments.map((segment) => {
              const labelPoint = polarToCartesian(WHEEL_SIZE / 2, WHEEL_SIZE / 2, RADIUS * 0.62, segment.centerAngle);
              const selected = displayWinner?.id === segment.id;
              return (
                <g key={segment.id}>
                  <path
                    d={describeSlice(segment.startAngle, segment.endAngle)}
                    fill={segment.color}
                    stroke={selected ? "rgba(243,181,67,0.95)" : "rgba(10,12,18,0.75)"}
                    strokeWidth={selected ? 4 : 1.5}
                    opacity={selected ? 1 : 0.9}
                  />
                  <text
                    x={labelPoint.x}
                    y={labelPoint.y}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fontSize={11}
                    fill="#0a0c12"
                    style={{ fontWeight: 700, pointerEvents: "none" }}
                  >
                    {segment.name} {asPercent(segment.probability, 0)}
                  </text>
                </g>
              );
            })}
          </g>
          <circle cx={WHEEL_SIZE / 2} cy={WHEEL_SIZE / 2} r={26} fill="#0f131d" stroke="#f3b543" strokeWidth={3} />
        </svg>
        <div className="absolute left-1/2 top-[-2px] h-0 w-0 -translate-x-1/2 border-l-[10px] border-r-[10px] border-t-[18px] border-l-transparent border-r-transparent border-t-[var(--accent-gold)]" />
      </div>

      <div className="flex items-center gap-2">
        <button
          type="button"
          className="rounded-lg border border-[var(--line)] px-3 py-1 text-sm text-[var(--text-main)] disabled:opacity-50"
          onClick={skipToResult}
          disabled={!skipEnabled || !isSpinning}
        >
          Skip
        </button>
        <span className="panel-subtle">{isSpinning ? "Wheel spinning..." : "Result ready"}</span>
      </div>

      {displayWinner !== null && (
        <div className="rounded-lg border border-[var(--line)] bg-[rgba(26,31,43,0.9)] px-4 py-3 text-center">
          <p className="text-sm font-semibold text-[var(--accent-gold)]">{displayWinner.name} wins</p>
          <p className="panel-subtle">
            Odds: {asPercent(displayWinner.probability)}{" "}
            {displayWinner.probability < 0.15 ? "| Upset!" : "| Favored win"}
          </p>
        </div>
      )}
    </div>
  );
}
