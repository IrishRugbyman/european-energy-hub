import { describe, expect, it } from 'vitest'
import { assertStyle, keySources, splitStyle, withKey, type StyleSpec } from './basemap'

function style(): StyleSpec {
  return {
    version: 8,
    sources: {
      carto: { type: 'vector', url: 'https://tiles.basemaps.cartocdn.com/vector/carto.streets/v1/tiles.json' },
      other: { type: 'vector', tiles: ['https://tiles.openfreemap.org/planet/{z}/{x}/{y}.pbf'] },
    },
    layers: [
      { id: 'background', type: 'background' },
      { id: 'water', type: 'fill' },
      { id: 'boundary_country', type: 'line' },
      { id: 'place_country_1', type: 'symbol' },
      { id: 'place_city', type: 'symbol' },
    ],
  }
}

describe('withKey', () => {
  it('appends the key to a CARTO URL with the right separator', () => {
    expect(withKey('https://a.cartocdn.com/s.json', 'k1')).toBe('https://a.cartocdn.com/s.json?key=k1')
    expect(withKey('https://a.cartocdn.com/s.json?x=1', 'k1')).toBe('https://a.cartocdn.com/s.json?x=1&key=k1')
  })
  it('leaves other hosts and a missing key alone', () => {
    expect(withKey('https://tiles.openfreemap.org/x', 'k1')).toBe('https://tiles.openfreemap.org/x')
    // '' rather than undefined: undefined would fall back to the real VITE_CARTO_KEY default
    expect(withKey('https://a.cartocdn.com/s.json', '')).toBe('https://a.cartocdn.com/s.json')
  })
})

describe('keySources', () => {
  it('keys CARTO TileJSON URLs and leaves the fallback host untouched', () => {
    const s = keySources(style(), 'k1')
    expect(s.sources!.carto.url).toMatch(/\?key=k1$/)
    expect(s.sources!.other.tiles![0]).not.toContain('key=')
  })
})

describe('assertStyle', () => {
  it('accepts a style document', () => {
    expect(assertStyle(style(), 'X').layers).toHaveLength(5)
  })
  it('rejects an error body served with HTTP 200', () => {
    expect(() => assertStyle({ error: 'API KEY REQUIRED' }, 'CARTO')).toThrow(/CARTO/)
    expect(() => assertStyle(null, 'CARTO')).toThrow()
  })
})

describe('splitStyle', () => {
  it('puts every non-symbol layer, background included, in the base', () => {
    expect(splitStyle(style(), 'base').layers.map((l) => l.id)).toEqual(['background', 'water', 'boundary_country'])
  })
  it('keeps only symbol layers in the labels half, so its canvas is transparent', () => {
    const ids = splitStyle(style(), 'labels').layers.map((l) => l.id)
    expect(ids).toEqual(['place_country_1', 'place_city'])
    expect(ids).not.toContain('background')
  })
  it('keeps the sources in both halves and never mutates the input', () => {
    const s = style()
    const base = splitStyle(s, 'base')
    base.layers[0].id = 'changed'
    base.sources!.carto.url = 'changed'
    expect(s.layers[0].id).toBe('background')
    expect(s.sources!.carto.url).not.toBe('changed')
    expect(splitStyle(s, 'labels').sources).toEqual(s.sources)
  })
  it('throws when the upstream style has no labels at all', () => {
    const s = style()
    s.layers = s.layers.filter((l) => l.type !== 'symbol')
    expect(() => splitStyle(s, 'labels')).toThrow(/no labels layers/)
  })
})
