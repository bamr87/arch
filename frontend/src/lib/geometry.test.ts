import { Position } from '@xyflow/react';
import { describe, expect, it } from 'vitest';
import { ends } from './geometry';

const box = (x: number, y: number) => ({ x, y, w: 100, h: 50 });

describe('ends of a line', () => {
  it('uses the sides that face each other', () => {
    expect(ends(box(0, 0), box(300, 20))).toMatchObject({
      from: Position.Right,
      to: Position.Left,
      sx: 100,
      tx: 300,
    });
    expect(ends(box(300, 0), box(0, 0))).toMatchObject({ from: Position.Left, to: Position.Right });
    expect(ends(box(0, 0), box(20, 300))).toMatchObject({
      from: Position.Bottom,
      to: Position.Top,
      sy: 50,
      ty: 300,
    });
    expect(ends(box(0, 300), box(0, 0))).toMatchObject({ from: Position.Top, to: Position.Bottom });
  });

  it('follows the layout when there is room, whatever the distance', () => {
    const [a, far] = [box(0, 0), box(200, 900)];
    expect(ends(a, far, 0, 'LR')).toMatchObject({ from: Position.Right, to: Position.Left });
    expect(ends(a, far, 0, 'TB')).toMatchObject({ from: Position.Bottom, to: Position.Top });
    // One above the other in a left-to-right layout: there is no room sideways.
    expect(ends(a, box(0, 900), 0, 'LR')).toMatchObject({ from: Position.Bottom, to: Position.Top });
    expect(ends(a, box(900, 10), 0, 'TB')).toMatchObject({ from: Position.Right, to: Position.Left });
  });

  it('keeps two opposite lines apart', () => {
    const there = ends(box(0, 0), box(300, 0), 9);
    const back = ends(box(300, 0), box(0, 0), -9);
    expect(there.sy).not.toBe(back.ty);
  });
});
