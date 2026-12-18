import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { DataReliabilityModule } from "./DataReliabilityModule";
import type { AuthUser } from "../types/api";

const mockAdmin: AuthUser = {
  id: 1,
  email: "admin@prophecy.ai",
  full_name: "Admin",
  role: "admin",
};

const mockDataHealth = {
  evaluated_at: "2026-12-10T10:00:00Z",
  inventory: {
    total_listings: 955,
    synthetic_listings: 955,
    real_listings: 0,
    duplicate_listings_flagged: 8,
    stale_listings_flagged: 4,
    total_transactions: 450,
    total_market_observations: 3320,
    quarantined_records_logged: 3,
    inconsistent_records_detected: 0,
    verified_official_sources: 0,
    total_registered_sources: 8,
  },
  freshness_summary: {
    latest_observation_period: "2026-12-01",
    latest_observation_collected_at: "2026-12-10T09:00:00Z",
    cities_with_series: 8,
    total_cities: 27,
    fresh_series_cities: 8,
    stale_series_cities: 0,
  },
  quality_scorecard: {
    overall_data_trust_score: 48.2,
    pipeline_hygiene_score: 88.5,
    trust_tier: "demonstration_and_partial",
    methodology_disclosure: "Synthetic demonstration baselines receive 0/30 on Verification Integrity by policy.",
    dimensions: [
      {
        name: "Verification Integrity (Non-Synthetic Share)",
        score: 0.0,
        max_score: 30.0,
        formula: "30 * (verified / total)",
        detail: "0 verified vs 4725 total",
      },
    ],
  },
  quality_checks: [
    {
      check_id: "duplicate_listing_detector",
      label: "Exact-Hash & Near-Duplicate Listing Suppression",
      entity: "PropertyListing",
      violations: 8,
      total_evaluated: 955,
      pass_rate_pct: 99.16,
    },
  ],
  indicator_attribution: [
    {
      measurement_type: "Asking Listing Prices",
      category: "asking_prices",
      record_count: 2600,
      verified_count: 0,
      synthetic_count: 2600,
      latest_observation_date: "2026-12-01",
      latest_collection_timestamp: "2026-12-10T09:00:00Z",
      source_attribution: "PROPHECY Synthetic Demonstration Generator",
      usage_boundary: "Reflects asking levels only.",
    },
  ],
  city_coverage: [
    {
      city_id: 2,
      city_name: "Noida",
      state_name: "Uttar Pradesh",
      region: "Delhi NCR",
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      localities_count: 4,
      verified_listings_count: 0,
      synthetic_listings_count: 190,
      transactions_count: 90,
      asking_months: 42,
      registered_months: 42,
      latest_observation_period: "2026-12-01",
      freshness_status: "fresh",
      missing_dimensions: ["verified_live_listings", "verified_rental_yield"],
    },
    {
      city_id: 22,
      city_name: "Kochi",
      state_name: "Kerala",
      region: "South",
      data_availability_status: "data_collection_pending",
      data_coverage_score: 0.0,
      localities_count: 0,
      verified_listings_count: 0,
      synthetic_listings_count: 0,
      transactions_count: 0,
      asking_months: 0,
      registered_months: 0,
      latest_observation_period: null,
      freshness_status: "no_observations",
      missing_dimensions: ["verified_live_listings", "asking_price_history"],
    },
  ],
  locality_coverage: [
    {
      locality_id: 10,
      locality_name: "Sector 62",
      city_name: "Noida",
      pin_code: "201309",
      data_availability_status: "demonstration_data_only",
      data_coverage_score: 0.9,
      listings_count: 45,
      transactions_count: 22,
      asking_months: 42,
      registered_months: 42,
      latest_observation_period: "2026-12-01",
      freshness_status: "fresh",
      missing_dimensions: ["verified_live_feed"],
    },
  ],
  sources: [
    {
      id: 1,
      name: "NHB RESIDEX Housing Price Index",
      slug: "nhb_residex",
      category: "official_housing_index",
      base_url: "https://residex.nhbonline.org.in/",
      connection_status: "adapter_only",
      verification_status: "adapter_pending",
      expected_cadence_hours: 720,
      freshness_status: "never_ingested",
      source_attribution: "National Housing Bank",
      auth_required: false,
      is_configured: false,
      robots_respected: true,
      license_notes: "Quarterly official bulletins.",
      last_checked_at: "2026-12-10T09:00:00Z",
      last_success_at: null,
      last_error: "No REST API.",
    },
  ],
  recent_ingestion_runs: [],
  quarantined_records: [],
};

describe("DataReliabilityModule Phase 1", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Trust Scorecard, Measurement Attribution, Source Registry, and City/Locality filters", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: true, json: async () => mockDataHealth } as Response))
    );

    render(<DataReliabilityModule user={mockAdmin} />);

    await waitFor(() => {
      expect(screen.getByText(/Data Trust & Provenance Centre/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/DEMONSTRATION DATA ONLY \(0 VERIFIED LIVE FEEDS\)/i)).toBeInTheDocument();
    expect(screen.getByText(/48.2 \/ 100/)).toBeInTheDocument();
    expect(screen.getByText("ADAPTER_PENDING")).toBeInTheDocument();
    expect(screen.getByText("Asking Listing Prices")).toBeInTheDocument();
    expect(screen.getByText(/Noida/)).toBeInTheDocument();

    // Filter cities by search
    const searchInput = screen.getByLabelText("Filter Coverage");
    fireEvent.change(searchInput, { target: { value: "Kochi" } });
    expect(screen.getByText(/Kochi/)).toBeInTheDocument();
    expect(screen.queryByText("42m / 42m")).not.toBeInTheDocument();

    // Switch to Localities tab
    fireEvent.change(searchInput, { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: /Localities \(1\)/i }));
    expect(screen.getByText(/Sector 62/)).toBeInTheDocument();
  });

  it("shows error banner with retry button on failure", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: false, status: 500, json: async () => ({ detail: "Telemetry outage" }) } as Response))
    );

    render(<DataReliabilityModule user={mockAdmin} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/Telemetry outage/i);
      expect(screen.getByRole("button", { name: /Retry/i })).toBeInTheDocument();
    });
  });

  it("renders D2 Official Indian Dataset Acquisition & Licence Registry table", async () => {
    const mockDatasets = {
      total_datasets: 2,
      approved_for_ingestion_count: 1,
      licence_verified_count: 1,
      datasets: [
        {
          id: 1,
          dataset_key: "rbi_hpi_all_india_quarterly",
          title: "RBI Quarterly All-India House Price Index (Base 2022-23 = 100)",
          publisher: "Reserve Bank of India (RBI)",
          source_classification: "official_regulator",
          data_category: "official_price_index",
          geographic_resolution: "national",
          temporal_coverage: "Q2:2025-26 to Q2:2026-27",
          license_name: "RBI Copyright Policy",
          license_status: "verified",
          approved_for_ingestion: true,
          acquisition_status: "approved_for_ingestion",
          publication_date: "2026-11-30",
          last_retrieved_at: "2026-12-12T09:00:00Z",
          sha256_checksum: "abcdef1234567890abcdef1234567890",
          record_count: 4,
          covered_geo_count: 1,
          known_limitations: "National aggregate index only.",
        },
      ],
    };

    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (String(url).includes("/system/official-datasets")) {
          return Promise.resolve({ ok: true, json: async () => mockDatasets } as Response);
        }
        return Promise.resolve({ ok: true, json: async () => mockDataHealth } as Response);
      })
    );

    render(<DataReliabilityModule user={mockAdmin} />);

    await waitFor(() => {
      expect(screen.getByText(/Official Indian Dataset Acquisition & Licence Registry/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/RBI Quarterly All-India House Price Index/i)).toBeInTheDocument();
    expect(screen.getByText(/sha256:abcdef1234567890/i)).toBeInTheDocument();
  });

  it("renders D3 National Data Readiness, Credentials, and Training Readiness panel", async () => {
    const mockD3Readiness = {
      credentials: [
        { env_var: "DATA_GOV_IN_API_KEY", source_slug: "data_gov_in", is_configured: false, required_for: "OGD API" },
        { env_var: "MOSPI_API_TOKEN", source_slug: "mospi", is_configured: false, required_for: "MoSPI CPI" },
      ],
      geographic_summary: {
        cities_total: 89,
        cities_ready_for_real_data_training: 0,
        coverage_breakdown: { verified_market_data: 0, official_reference_only: 17, synthetic_demo_only: 5 },
        training_eligibility_breakdown: { NOT_READY_GEOGRAPHIC_ONLY: 67 },
      },
      separated_readiness_scores: {
        mean_city_data_quality_score: 36.2,
        mean_city_data_coverage_score: 3.1,
        mean_city_data_freshness_score: 0.0,
        mean_city_provenance_score: 40.4,
        quarantined_open_records: 0,
        note: "Scores remain strictly separated; zero verified city market models are marked ready.",
      },
    };

    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (String(url).includes("/system/d3/readiness")) {
          return Promise.resolve({ ok: true, json: async () => mockD3Readiness } as Response);
        }
        return Promise.resolve({ ok: true, json: async () => mockDataHealth } as Response);
      })
    );

    render(<DataReliabilityModule user={mockAdmin} />);

    await waitFor(() => {
      expect(screen.getByText(/Phase D3 National Data Readiness & Credential Posture/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/Verified Market Cities: 0\/89/i)).toBeInTheDocument();
    expect(screen.getByText(/Training Ready: 0\/89/i)).toBeInTheDocument();
    expect(screen.getByText(/DATA_GOV_IN_API_KEY: MISSING/i)).toBeInTheDocument();
    expect(screen.getByText(/Manual Official Import Staging:/i)).toBeInTheDocument();
  });

  it("renders D3.9 A-G separation ledger, city readiness blockers, and preview-confirm import controls", async () => {
    const mockD3WithCities = {
      credentials: [],
      geographic_summary: {
        cities_total: 89,
        cities_ready_for_real_data_training: 0,
        coverage_breakdown: { verified_market_data: 0, official_reference_only: 17, synthetic_demo_only: 8 },
        training_eligibility_breakdown: { NOT_READY_SYNTHETIC_DEMO_ONLY: 8 },
      },
      separated_readiness_scores: {
        mean_city_data_quality_score: 40.6,
        mean_city_data_coverage_score: 6.7,
        mean_city_data_freshness_score: 17.0,
        mean_city_provenance_score: 41.9,
        quarantined_open_records: 12634,
        note: "Scores remain strictly separated.",
      },
      cities: [
        {
          city_id: 2,
          city_name: "Noida",
          state_name: "Uttar Pradesh",
          official_hpi_city_rows: 0,
          state_economic_indicators: 178,
          historical_months_verified: 0,
          freshness_status: "synthetic_only",
          coverage_classification: "synthetic_demo_only",
          training_eligibility_status: "NOT_READY_SYNTHETIC_DEMO_ONLY",
          real_data_training_ready: false,
          primary_blocker: "Synthetic NCR baseline only; commercial listings/IGRS transactions unconfigured",
        },
      ],
    };

    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (String(url).includes("/system/d3/readiness")) {
          return Promise.resolve({ ok: true, json: async () => mockD3WithCities } as Response);
        }
        return Promise.resolve({
          ok: true,
          json: async () => ({
            ...mockDataHealth,
            inventory: {
              ...mockDataHealth.inventory,
              verified_official_indices: 1143,
              cpi_housing_indicators_count: 6580,
              verified_transactions: 0,
              verified_market_observations: 0,
              verified_rental_observations: 0,
              quarantined_table_records: 12634,
            },
          }),
        } as Response);
      })
    );

    render(<DataReliabilityModule user={mockAdmin} />);
    await waitFor(() => {
      expect(screen.getByText(/Separated Data Category Ledger/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/A\. Official Aggregate/i)).toBeInTheDocument();
    expect(screen.getByText(/B\. Verified Listings/i)).toBeInTheDocument();
    expect(screen.getByText(/C\. Verified Transactions/i)).toBeInTheDocument();
    expect(screen.getByText(/D\. Verified Market Obs/i)).toBeInTheDocument();
    expect(screen.getByText(/E\. Verified Rentals/i)).toBeInTheDocument();
    expect(screen.getByText(/F\. Synthetic Demo/i)).toBeInTheDocument();
    expect(screen.getByText(/G\. Quarantined/i)).toBeInTheDocument();
    expect(screen.getByText(/Controlled Property-Level Dataset Import/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Preview & Validate/i })).toBeInTheDocument();
    expect(screen.getByText(/NOT_READY_SYNTHETIC_DEMO_ONLY \(0m\/24m\)/i)).toBeInTheDocument();
  });

  it("validates unsupported upload extensions and renders authorization feedback cleanly", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (String(url).includes("/system/d3/readiness")) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              credentials: [],
              geographic_summary: {
                cities_total: 89,
                cities_ready_for_real_data_training: 0,
                coverage_breakdown: {},
                training_eligibility_breakdown: {},
              },
              separated_readiness_scores: {
                mean_city_data_quality_score: 40,
                mean_city_data_coverage_score: 10,
                mean_city_data_freshness_score: 20,
                mean_city_provenance_score: 40,
                quarantined_open_records: 0,
                note: "Separated scores",
              },
              cities: [],
            }),
          } as Response);
        }
        if (String(url).includes("/system/official-datasets")) {
          return Promise.resolve({
            ok: true,
            json: async () => ({
              total_datasets: 1,
              approved_for_ingestion_count: 1,
              licence_verified_count: 1,
              datasets: [
                {
                  id: 1,
                  dataset_key: "licensed_residential_listings_and_rentals",
                  title: "Licensed Partner Residential Feed",
                  publisher: "Partner",
                  source_classification: "licensed_commercial",
                  data_category: "asking_listings",
                  geographic_resolution: "locality",
                  temporal_coverage: "Active",
                  license_name: "Commercial Licence",
                  license_status: "verified",
                  approved_for_ingestion: true,
                  is_ingestion_permitted: true,
                  allow_storage: true,
                  allow_commercial_use: false,
                  acquisition_status: "approved_for_ingestion",
                  publication_date: null,
                  last_retrieved_at: null,
                  sha256_checksum: null,
                  record_count: 0,
                  covered_geo_count: 0,
                  known_limitations: "Requires partner key",
                },
              ],
            }),
          } as Response);
        }
        return Promise.resolve({
          ok: true,
          json: async () => mockDataHealth,
        } as Response);
      })
    );

    render(<DataReliabilityModule user={mockAdmin} />);
    await waitFor(() => {
      expect(screen.getByText(/AUTH READY: VERIFIED/i)).toBeInTheDocument();
    });

    const input = screen.getByLabelText(/Upload CSV, JSON, or XLSX dataset/i) as HTMLInputElement;
    const badFile = new File(["MZbinary"], "malware.exe", { type: "application/x-msdownload" });
    fireEvent.change(input, { target: { files: [badFile] } });
    expect(screen.getByRole("alert")).toHaveTextContent(/Unsupported file extension/i);
    expect(screen.getByRole("button", { name: /Preview & Validate/i })).toBeDisabled();
  });
});
