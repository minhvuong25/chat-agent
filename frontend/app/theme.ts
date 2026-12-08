import type { ThemeConfig } from "antd";

export const SHOP_NAME = process.env.NEXT_PUBLIC_SHOP_NAME || "Shop Demo";

// Palette: mist background, ink text, lagoon (teal) accent, brick for warnings.
export const COLORS = {
  mist: "#F3F5F7",
  ink: "#17202B",
  slate: "#5B6675",
  line: "#E3E7EC",
  lagoon: "#0E7C86",
  lagoonSoft: "#E3F3F4",
  brick: "#B54708",
  leaf: "#1A7F4B",
};

export const FONT_LINKS =
  "https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&family=JetBrains+Mono:wght@500;600&display=swap";

export const theme: ThemeConfig = {
  token: {
    colorPrimary: COLORS.lagoon,
    colorText: COLORS.ink,
    colorTextSecondary: COLORS.slate,
    colorBorder: COLORS.line,
    colorBgLayout: COLORS.mist,
    borderRadius: 10,
    fontFamily: "'Be Vietnam Pro', system-ui, -apple-system, 'Segoe UI', sans-serif",
    fontSize: 15,
  },
  components: {
    Layout: { headerBg: "#fff", siderBg: "#fff", headerPadding: "0 16px", headerHeight: 60 },
    Menu: { itemBg: "transparent", itemSelectedBg: COLORS.lagoonSoft, itemSelectedColor: COLORS.lagoon },
  },
};
