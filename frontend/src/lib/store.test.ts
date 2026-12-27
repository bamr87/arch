import { beforeEach, describe, expect, it } from 'vitest';
import { blankElement, blankModel } from './model';
import { useStudio } from './store';

const s = () => useStudio.getState();
const add = (id: string) =>
  s().edit((m) => m.elements.push(blankElement({ id, kind: 'container', type: 'service', name: id })));

beforeEach(() => {
  s().close();
  s().open({ id: 'x', revision: 'r1', model: blankModel('X') });
});

describe('history', () => {
  it('undoes and redoes, and is clean again at the saved state', () => {
    add('a');
    add('b');
    s().undo();
    expect(s().model?.elements.map((e) => e.id)).toEqual(['a']);
    s().redo();
    expect(s().model?.elements).toHaveLength(2);
    s().undo();
    s().undo();
    expect(s().model).toBe(s().saved);
    s().undo();
    expect(s().model).toBe(s().saved);
  });

  it('joins edits with the same key into one step', () => {
    for (const name of ['A', 'AB', 'ABC']) s().edit((m) => (m.name = name), 'name');
    s().undo();
    expect(s().model?.name).toBe('X');
  });

  it('starts a new future after an edit', () => {
    add('a');
    s().undo();
    add('b');
    s().redo();
    expect(s().model?.elements.map((e) => e.id)).toEqual(['b']);
  });

  it('follows a save made elsewhere, and undo brings back what was open', () => {
    add('a');
    s().markSaved(s().model!, 'r2');
    s().follow({ id: 'x', revision: 'r3', model: blankModel('Theirs') });
    expect([s().model?.name, s().revision, s().model === s().saved]).toEqual(['Theirs', 'r3', true]);
    s().undo();
    expect(s().model?.elements.map((e) => e.id)).toEqual(['a']);
    expect(s().model).not.toBe(s().saved);
  });

  it('forgets a selection that no longer exists', () => {
    add('a');
    s().select({ elements: ['a'] });
    s().undo();
    expect(s().selection.elements).toEqual([]);
  });
});

describe('text typed by hand', () => {
  it('is kept only while it still says the same as the model', () => {
    const next = { ...blankModel('Y') };
    s().type('# mine\nname: Y', next);
    expect(s().text).toContain('# mine');
    expect(s().model?.name).toBe('Y');
    add('a');
    expect(s().text).toBeNull();
  });
});
