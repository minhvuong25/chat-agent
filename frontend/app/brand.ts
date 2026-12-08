import { SHOP_NAME } from "./theme";

// How this shop's chat looks, loaded from the backend when the chat frame opens (see embed/page.tsx).
export type Contact = { label: string; value: string; url: string };
export type Brand = { name: string; botName: string; color: string; greeting: string; suggestions: string[]; contacts: Contact[] };

let brand: Brand = { name: SHOP_NAME, botName: "", color: "", greeting: "", suggestions: [], contacts: [] };

export const getBrand = (): Brand => brand;
export const setBrand = (b: Partial<Brand>) => { brand = { ...brand, ...b }; };
