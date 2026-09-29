import { Camera, GeoJSONSource, Layer, Map } from "@maplibre/maplibre-react-native";
import type { FeatureCollection } from "geojson";
import { View } from "react-native";
import { displayCoordinates, indicativeMeasurements } from "../domain/geometry.ts";
import type { Observation } from "../domain/types.ts";
import { Copy } from "./components.tsx";

export function BoundaryMap({ points }: { points: Observation[] }) {
  const coordinates = displayCoordinates(points);
  const measurements = indicativeMeasurements(points);
  const data: FeatureCollection = { type: "FeatureCollection", features: [
    ...coordinates.map(coordinates => ({ type: "Feature" as const, properties: {}, geometry: { type: "Point" as const, coordinates } })),
    ...(coordinates.length >= 2 ? [{ type: "Feature" as const, properties: {}, geometry: { type: "LineString" as const, coordinates } }] : []),
  ] };
  return <View style={{ gap: 8 }}>
    <Map style={{ height: 260, borderRadius: 12 }} mapStyle={{ version: 8, sources: {}, layers: [{ id: "paper", type: "background", paint: { "background-color": "#e1e9dc" } }] }}>
      <Camera key={coordinates.length ? "captured" : "empty"} center={coordinates[0] ?? [-11.8, 8.5]} zoom={coordinates.length ? 17 : 6}/>
      <GeoJSONSource id="observations" data={data}>
        <Layer id="boundary" type="line" filter={["==", ["geometry-type"], "LineString"]} paint={{ "line-color": "#176b4f", "line-width": 3 }}/>
        <Layer id="points" type="circle" filter={["==", ["geometry-type"], "Point"]} paint={{ "circle-color": "#176b4f", "circle-radius": 5, "circle-stroke-width": 2, "circle-stroke-color": "#ffffff" }}/>
      </GeoJSONSource>
    </Map>
    <Copy>Local boundary view · no downloaded basemap. Phone observations require professional review.</Copy>
    {measurements && <Copy>Indicative area {measurements.areaM2.toFixed(1)} m² · perimeter {measurements.perimeterM.toFixed(1)} m. Not cadastral measurements.</Copy>}
  </View>;
}
