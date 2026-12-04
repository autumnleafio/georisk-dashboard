"use client";

import dynamic from "next/dynamic";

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

/**
 * Leaflet depends on the browser (window/document). We must disable SSR.
 */
const WorldMapLeafletClient = dynamic(() => import("./WorldMapLeafletClient"), {
  ssr: false,
  loading: () => (
    <div
      style={{
        height: 520,
        display: "grid",
        placeItems: "center",
        border: "1px solid #eee",
        borderRadius: 14,
      }}
    >
      Loading map…
    </div>
  ),
});

export default function WorldMapLeaflet(props: Props) {
  return <WorldMapLeafletClient {...props} />;
}
