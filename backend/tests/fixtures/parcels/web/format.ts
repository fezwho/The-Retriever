export const formatPrice = (amount: number, currency = "EUR"): string =>
  new Intl.NumberFormat("nl-NL", { style: "currency", currency }).format(amount);

export function relativeDay(date: Date, today: Date): string {
  const days = Math.round((date.getTime() - today.getTime()) / 86_400_000);
  if (days === 0) return "today";
  if (days === 1) return "tomorrow";
  return date.toLocaleDateString();
}
