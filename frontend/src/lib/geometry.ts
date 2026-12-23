/** Where a line leaves one box and enters another. */

import { Position } from '@xyflow/react';

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Ends {
  sx: number;
  sy: number;
  tx: number;
  ty: number;
  from: Position;
  to: Position;
}

/** The least gap a line can bend in. */
const ROOM = 40;

const point = (r: Rect, side: Position, shift: number) =>
  side === Position.Left || side === Position.Right
    ? { x: side === Position.Left ? r.x : r.x + r.w, y: r.y + r.h / 2 + shift }
    : { x: r.x + r.w / 2 + shift, y: side === Position.Top ? r.y : r.y + r.h };

/**
 * Two facing sides. Lines run the way the layout does when there is room between the boxes that
 * way, and otherwise across the widest gap. The SVG export follows the same rule. `shift` moves
 * the line off centre, so that two opposite lines do not lie on top of each other.
 */
export function ends(a: Rect, b: Rect, shift = 0, direction: 'LR' | 'TB' = 'LR'): Ends {
  const right = b.x - (a.x + a.w);
  const left = a.x - (b.x + b.w);
  const down = b.y - (a.y + a.h);
  const up = a.y - (b.y + b.h);
  const x = Math.max(right, left);
  const y = Math.max(down, up);
  const sideways = direction === 'LR' ? x >= ROOM || x >= y : y < ROOM && x >= y;
  const widest = sideways ? x : y;
  const [from, to] =
    sideways && widest === right
      ? [Position.Right, Position.Left]
      : sideways
        ? [Position.Left, Position.Right]
        : widest === down
          ? [Position.Bottom, Position.Top]
          : [Position.Top, Position.Bottom];
  const s = point(a, from, shift);
  const t = point(b, to, shift);
  return { sx: s.x, sy: s.y, tx: t.x, ty: t.y, from, to };
}
