/**
 * Maps absolute unix time <-> fractional bar index ("logical" position).
 *
 * lightweight-charts can only convert times that are exactly on a bar; drawings
 * (rays, fibs projected forward, lines anchored between bars) need positions
 * off the data, so we work in logical space and extrapolate past either end
 * using the median bar step.
 */
export interface TimeAxis {
  unixToLogical(unix: number): number;
  logicalToUnix(logical: number): number;
  readonly step: number;
  readonly length: number;
}

function medianStep(times: number[]): number {
  if (times.length < 2) return 300;
  const diffs: number[] = [];
  for (let i = 1; i < times.length; i += 1) {
    const d = times[i] - times[i - 1];
    if (d > 0) diffs.push(d);
  }
  if (!diffs.length) return 300;
  diffs.sort((a, b) => a - b);
  return diffs[Math.floor(diffs.length / 2)];
}

/** `times` must be strictly ascending (use cleanPoints()). */
export function createTimeAxis(times: number[]): TimeAxis {
  const n = times.length;
  const step = medianStep(times);

  const unixToLogical = (unix: number): number => {
    if (n === 0) return 0;
    if (unix <= times[0]) return (unix - times[0]) / step;
    if (unix >= times[n - 1]) return n - 1 + (unix - times[n - 1]) / step;
    let lo = 0;
    let hi = n - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (times[mid] <= unix) lo = mid;
      else hi = mid;
    }
    const span = times[hi] - times[lo];
    return lo + (span > 0 ? (unix - times[lo]) / span : 0);
  };

  const logicalToUnix = (logical: number): number => {
    if (n === 0) return 0;
    if (logical <= 0) return times[0] + logical * step;
    if (logical >= n - 1) return times[n - 1] + (logical - (n - 1)) * step;
    const lo = Math.floor(logical);
    const frac = logical - lo;
    return times[lo] + frac * (times[lo + 1] - times[lo]);
  };

  return { unixToLogical, logicalToUnix, step, length: n };
}
