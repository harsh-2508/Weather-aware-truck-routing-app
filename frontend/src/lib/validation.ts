import type { WaypointInput } from "../types/api";

export interface TripFormErrors {
  origin?: string;
  destination?: string;
  departure?: string;
  loadWeightLb?: string;
}

export function validateTripForm(params: {
  origin: WaypointInput | null;
  destination: WaypointInput | null;
  departureLocal: string;
  loadWeightInput: string;
  now?: Date;
}): TripFormErrors {
  const errors: TripFormErrors = {};
  const now = params.now ?? new Date();

  if (!params.origin) {
    errors.origin = "Select an origin from the suggestions.";
  }
  if (!params.destination) {
    errors.destination = "Select a destination from the suggestions.";
  }
  if (
    params.origin &&
    params.destination &&
    Math.abs(params.origin.lat - params.destination.lat) < 0.01 &&
    Math.abs(params.origin.lng - params.destination.lng) < 0.01
  ) {
    errors.destination = "Destination must be at least 1 mile from origin.";
  }

  const depDate = new Date(params.departureLocal);
  if (!params.departureLocal || Number.isNaN(depDate.getTime())) {
    errors.departure = "Enter a valid departure date and time.";
  } else {
    const oneHourAgo = now.getTime() - 60 * 60 * 1000;
    const sevenDaysAhead = now.getTime() + 7 * 24 * 60 * 60 * 1000;
    if (depDate.getTime() < oneHourAgo) {
      errors.departure = "Departure cannot be more than 1 hour in the past.";
    } else if (depDate.getTime() > sevenDaysAhead) {
      errors.departure = "Departure must be within the 7-day forecast horizon.";
    }
  }

  const weight = Number(params.loadWeightInput);
  if (
    !params.loadWeightInput.trim() ||
    !Number.isInteger(weight) ||
    weight <= 0 ||
    weight > 100_000
  ) {
    errors.loadWeightLb = "Enter a whole load weight between 1 and 100,000 lb.";
  }

  return errors;
}
