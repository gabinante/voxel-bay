// The region on show. Its pages, tiles and feeds all live under /r/<id>/; without that prefix it is the Bay Area.
export type View = [lon: number, lat: number, dist: number, heading: number, tilt: number, y?: number]
export interface Place { id: string; name: string; place: string; box: [west: number, south: number, east: number, north: number]; view?: View }
export interface Region { id: string; name: string; place: string; tz: string; sea: boolean; views: Record<string, View>; sources: [string, string, string, string][] | null; layers: { id: string; label: string; kind?: string; color?: string }[]; regions: Place[] }
export const BASE = /^\/r\/[a-z0-9-]+/.exec(location.pathname)?.[0] ?? '', baseOf = (id: string) => id === 'bay' ? '' : `/r/${id}`
