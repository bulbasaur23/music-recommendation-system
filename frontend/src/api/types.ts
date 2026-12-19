/** API shapes, generated from the backend's OpenAPI schema (`npm run gen:api`). */
import type { components } from './schema'

type Schemas = components['schemas']

export type MapOut = Schemas['MapOut']
export type MapSongs = Schemas['MapSongs']
export type MapPoint = Schemas['MapPoint']
export type SongOut = Schemas['SongOut']
export type RecommendationsOut = Schemas['RecommendationsOut']
export type RecommendationOut = Schemas['RecommendationOut']
export type ReadyOut = Schemas['ReadyResponse']
export type SearchOut = Schemas['SearchOut']
export type AnalyzeOut = Schemas['AnalyzeOut']
export type ProfileOut = Schemas['ProfileOut']
export type TraitOut = Schemas['TraitOut']
