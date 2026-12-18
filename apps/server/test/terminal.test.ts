import { describe, expect, it } from 'vitest';
import { shellQuote, terminalScript } from '../src/terminal.ts';

describe('terminal script (ADR-023)', () => {
  it('quotes the folder and command so nothing is interpreted by the shell', () => {
    expect(shellQuote('/Users/dev/api')).toBe('/Users/dev/api');
    expect(shellQuote("my app's $(id)")).toBe(`'my app'\\''s $(id)'`);
    const script = terminalScript("/work/my app's", ['claude', '--resume', 'abc-123']);
    expect(script.split('\n')).toEqual([
      '#!/bin/sh',
      '# Opened by VibeOS (ADR-023): resume an agent session in this window.',
      'rm -f -- "$0"',
      `cd -- '/work/my app'\\''s' || exit 1`,
      'exec claude --resume abc-123',
      '',
    ]);
    expect(() => terminalScript('/work', [])).toThrow();
  });
});
