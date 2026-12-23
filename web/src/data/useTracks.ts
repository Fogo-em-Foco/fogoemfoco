import { fetchTracks } from './api'
import { coversOrbit, type TracksResponse } from './tracks'
import { useLayer, type LayerState, type LayerView } from './useLayer'

export type TracksView = LayerView<TracksResponse>
export type TracksState = LayerState<TracksResponse>

/** Trajetórias do dia: a resposta traz o dia todo, e à meia-noite a anterior ainda vale 15 minutos. */
export const useTracks = (day: string | null, isToday: boolean, on: boolean) =>
  useLayer(day, isToday, on, fetchTracks, coversOrbit)
