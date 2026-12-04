"use client";

import { useRouter } from "next/navigation";

type TitleRefreshProps = {
  title: string;
};

export default function TitleRefresh({ title }: TitleRefreshProps) {
  const router = useRouter();

  return (
    <button
      type="button"
      onClick={() => {
        if (typeof window !== "undefined") {
          window.dispatchEvent(new CustomEvent("georisk:refresh"));
        }
        router.refresh();
      }}
      title="Refresh"
      style={{
        background: "none",
        border: "none",
        padding: 0,
        font: "inherit",
        color: "inherit",
        cursor: "pointer",
        textDecoration: "none",
      }}
    >
      {title}
    </button>
  );
}
