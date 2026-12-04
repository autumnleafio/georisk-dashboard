"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { GeoJSON, MapContainer, TileLayer } from "react-leaflet";
import type {
  GeoJsonObject,
  Feature,
  FeatureCollection,
  Geometry,
} from "geojson";
import L from "leaflet";
import type { Layer } from "leaflet";

// Fix default marker icon URLs for bundlers (even if we don't use markers today).
// This prevents surprise "missing marker icon" issues later.
delete (L.Icon.Default.prototype as unknown as { _getIconUrl?: unknown })
  ._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: "/leaflet/marker-icon-2x.png",
  iconUrl: "/leaflet/marker-icon.png",
  shadowUrl: "/leaflet/marker-shadow.png",
});

type CountrySummary = {
  iso3: string;
  name: string;
  risk_score: number;
  confidence?: number;
  report_count?: number;
};

type Props = {
  countries: CountrySummary[];
  heightPx?: number;
  showReports?: boolean;
  onSelectCountry?: (iso3: string) => void;
};

type HoverInfo = {
  iso3: string;
  name: string;
  riskScore: number | null;
  confidence: number | null;
  reportCount: number | null;
};

type FeatureProps = Record<string, unknown>;
type CountryFeature = Feature<Geometry, FeatureProps>;
type CountryCollection = FeatureCollection<Geometry, FeatureProps>;

function indexByIso3(
  countries: CountrySummary[],
): Record<string, CountrySummary> {
  const idx: Record<string, CountrySummary> = {};
  for (const c of countries) idx[c.iso3.toUpperCase()] = c;
  return idx;
}

/**
 * Map a numeric score (0..100) to a simple color ramp.
 * Intentionally coarse; we can refine (quantiles, legend, etc.) later.
 */
function fillForScore(score: number | null): string {
  if (score == null) return "#f2f2f2";
  if (score >= 70) return "#ef4444"; // High
  if (score >= 40) return "#f59e0b"; // Medium
  return "#22c55e"; // Low
}

function getIso3FromFeature(f: CountryFeature): string | null {
  const p = (f.properties ?? {}) as Record<string, unknown>;

  // This GeoJSON dataset stores ISO3 here.
  const raw = p["ISO3166-1-Alpha-3"];

  if (typeof raw !== "string") return null;

  const iso3 = raw.trim().toUpperCase();

  // Some datasets use placeholders like "-99".
  if (!iso3 || iso3 === "-99") return null;

  return iso3;
}

function getNameFromFeature(f: CountryFeature): string {
  const p = (f.properties ?? {}) as Record<string, unknown>;
  const raw = p["name"];
  return typeof raw === "string" ? raw : "Unknown";
}

/**
 * Narrow a Leaflet layer to L.Path so we can call setStyle safely.
 */
function isPathLayer(layer: Layer): layer is L.Path {
  return "setStyle" in layer;
}

export default function WorldMapLeafletClient({
  countries,
  heightPx = 520,
  showReports = false,
  onSelectCountry,
}: Props) {
  const legendHeight = showReports ? 76 : 52;
  const totalHeight = Math.max(320, heightPx);
  const mapHeight = Math.max(220, totalHeight - legendHeight);
  const idx = useMemo(() => indexByIso3(countries), [countries]);

  const [geo, setGeo] = useState<CountryCollection | null>(null);
  const [hover, setHover] = useState<HoverInfo | null>(null);

  // Delay hover clearing to reduce flicker at polygon boundaries.
  const clearTimerRef = useRef<number | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      const res = await fetch("/geo/countries.geojson", {
        cache: "force-cache",
      });
      if (!res.ok) throw new Error(`Failed to load GeoJSON: ${res.status}`);
      const data = (await res.json()) as GeoJsonObject;

      // We expect a FeatureCollection; keep it typed for safer access.
      if (!cancelled) setGeo(data as CountryCollection);
    }

    load().catch((e) => {
      console.error(e);
      if (!cancelled) setGeo(null);
    });

    return () => {
      cancelled = true;

      // Cleanup timer on unmount.
      if (clearTimerRef.current != null) {
        window.clearTimeout(clearTimerRef.current);
        clearTimerRef.current = null;
      }
    };
  }, []);

  const geoStyle = (feature?: CountryFeature) => {
    if (!feature) return {};
    const iso3 = getIso3FromFeature(feature);
    const c = iso3 ? idx[iso3] : undefined;

    return {
      fillColor: fillForScore(c ? c.risk_score : null),
      fillOpacity: 0.85,
      color: "#ffffff",
      weight: 0.6,
      opacity: 1,
    };
  };

  const onEachFeature = (feature: CountryFeature, layer: Layer) => {
    const iso3 = getIso3FromFeature(feature);
    const name = getNameFromFeature(feature);
    const c = iso3 ? idx[iso3] : undefined;

    layer.on({
      mouseover: () => {
        // Cancel any pending clear to avoid flicker.
        if (clearTimerRef.current != null) {
          window.clearTimeout(clearTimerRef.current);
          clearTimerRef.current = null;
        }

        setHover({
          iso3: iso3 ?? "N/A",
          name,
          riskScore: c ? c.risk_score : null,
          confidence: c?.confidence ?? null,
          reportCount: c?.report_count ?? null,
        });

        if (isPathLayer(layer))
          layer.setStyle({ weight: 1.2, fillOpacity: 0.95 });
      },

      mouseout: () => {
        // Delay clear slightly to reduce rapid enter/leave flicker.
        clearTimerRef.current = window.setTimeout(() => {
          setHover(null);
          clearTimerRef.current = null;
        }, 120);

        if (isPathLayer(layer))
          layer.setStyle({ weight: 0.6, fillOpacity: 0.85 });
      },

      click: () => {
        if (!iso3) return;
        if (onSelectCountry) {
          if (c) onSelectCountry(iso3);
          return;
        }

        // Navigate to the country page. (The page handles 404 gracefully.)
        window.location.assign(`/country/${iso3}`);
      },
    });
  };

  return (
    <div
      style={{
        position: "relative",
        border: "1px solid #e5e5e5",
        borderRadius: 14,
        overflow: "hidden",
        background: "#fff",
        color: "#111",
        height: totalHeight,
        display: "flex",
        flexDirection: "column",
      }}
    >
      <div style={{ height: mapHeight }}>
        <MapContainer
          center={[20, 0]}
          zoom={2}
          minZoom={2}
          scrollWheelZoom={false}
          style={{ height: "100%", width: "100%" }}
          worldCopyJump
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {geo && (
            <GeoJSON
              data={geo}
              style={geoStyle}
              onEachFeature={onEachFeature}
            />
          )}
        </MapContainer>
      </div>

      {/* Fixed info bar (no overlap with the map, no flicker). */}
      <div
        style={{
          display: "flex",
          gap: 12,
          flexWrap: showReports ? "wrap" : "nowrap",
          alignItems: "center",
          padding: 10,
          borderTop: "1px solid #e5e5e5",
          fontSize: 12,
          background: "#fff",
          color: "#111",
          height: legendHeight,
          boxSizing: "border-box",
          flex: "0 0 auto",
        }}
      >
        {/* Legend */}
        <span>
          <span
            style={{
              display: "inline-block",
              width: 10,
              height: 10,
              background: "#22c55e",
              borderRadius: 2,
              marginRight: 6,
            }}
          />
          {showReports ? "1–9 reports" : "Low"}
        </span>
        <span>
          <span
            style={{
              display: "inline-block",
              width: 10,
              height: 10,
              background: "#f59e0b",
              borderRadius: 2,
              marginRight: 6,
            }}
          />
          {showReports ? "10–49" : "Medium"}
        </span>
        <span>
          <span
            style={{
              display: "inline-block",
              width: 10,
              height: 10,
              background: "#ef4444",
              borderRadius: 2,
              marginRight: 6,
            }}
          />
          {showReports ? "50+" : "High"}
        </span>

        {showReports && <span>Gray: no mapped reports</span>}

        {/* Hover info */}
        <span style={{ marginLeft: 14, color: "#444" }}>
          {hover ? (
            <>
              <b style={{ color: "#111" }}>
                {hover.name} ({hover.iso3})
              </b>
              {showReports ? (
                <> · {hover.reportCount ?? 0} linked reports</>
              ) : (
                <>
                  {" · Risk "}
                  <b>{hover.riskScore?.toFixed(1) ?? "N/A"}</b>
                  {" · Confidence "}
                  <b>
                    {hover.confidence == null
                      ? "N/A"
                      : `${Math.round(hover.confidence * 100)}%`}
                  </b>
                </>
              )}
            </>
          ) : (
            <span style={{ color: "#666" }}>
              {showReports
                ? "Select a colored country to see its sources"
                : "Hover a country to preview, click to open details"}
            </span>
          )}
        </span>

        {/* Coverage */}
        <span style={{ marginLeft: "auto", color: "#666" }}>
          {showReports
            ? `Reports for ${countries.length} countries and territories`
            : `Data coverage: ${countries.length} countries`}
        </span>
      </div>
    </div>
  );
}
