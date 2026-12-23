// Fuel and carbon cost of a CCGT and a coal plant, with the constants the backend serves its
// CSS and CDS with (quant_lib.power PRESET_MARKET_DATA). The gas factor is per gross MWh, the
// basis TTF is quoted on: 0.20196 t per net MWh x 0.90.
export const GAS_EFF = 0.49
export const COAL_EFF = 0.36
/** tCO2 per MWh of electricity. */
export const GAS_EF = (0.20196 * 0.9) / GAS_EFF
export const COAL_EF = 0.96

export interface FuelInputs {
  ttf: number | null
  eua: number | null
  coal_eur_mwh: number | null
}

export function computeFuelCosts(r: FuelInputs) {
  const gasFC = r.ttf != null ? r.ttf / GAS_EFF : null
  const gasCO2 = r.eua != null ? r.eua * GAS_EF : null
  const coalFC = r.coal_eur_mwh != null ? r.coal_eur_mwh / COAL_EFF : null
  const coalCO2 = r.eua != null ? r.eua * COAL_EF : null
  const ccgtMC = gasFC != null && gasCO2 != null ? gasFC + gasCO2 : null
  const coalMC = coalFC != null && coalCO2 != null ? coalFC + coalCO2 : null
  return { gasFC, gasCO2, coalFC, coalCO2, ccgtMC, coalMC }
}

/** EUA price at which gas and coal cost the same (FSS = 0). */
export function euaSwitchThreshold(ttf: number | null, coalEurMwh: number | null): number | null {
  if (ttf == null || coalEurMwh == null) return null
  return (ttf / GAS_EFF - coalEurMwh / COAL_EFF) / (COAL_EF - GAS_EF)
}
