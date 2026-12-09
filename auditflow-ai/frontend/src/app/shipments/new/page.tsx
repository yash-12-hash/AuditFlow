"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { AppShell } from "@/components/AppShell";
import { AlertBanner } from "@/components/ui/StatusBadge";
import {
  Button,
  INPUT_CLASSES,
  PageHeader,
  SELECT_CLASSES,
  SurfaceCard,
} from "@/components/ui/Primitives";
import { apiFetch } from "@/lib/api";

const schema = z.object({
  reference_number: z.string().min(2, "Reference number is required"),
  direction: z.enum(["import", "export"]),
  exporter_name: z.string().min(2, "Exporter name is required"),
  importer_name: z.string().min(2, "Importer name is required"),
  origin_country: z.string().optional(),
  destination_country: z.string().optional(),
  shipment_date: z.string().optional(),
  transport_mode: z.enum(["sea", "air", "road", "rail", "multimodal"]),
  currency: z.string().min(3).max(10),
  product_summary: z.string().optional(),
  container_numbers: z.string().optional(),
});

type FormValues = z.infer<typeof schema>;

export default function NewShipmentPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      direction: "import",
      transport_mode: "sea",
      currency: "USD",
      destination_country: "India",
    },
  });

  const onSubmit = async (values: FormValues) => {
    setError(null);
    try {
      const payload = {
        ...values,
        shipment_date: values.shipment_date || null,
      };
      const created = await apiFetch<{ id: string }>("/shipments", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      router.push(`/shipments/${created.id}`);
    } catch (err: any) {
      setError(err?.message || "Failed to create shipment");
    }
  };

  return (
    <AppShell>
      <div className="max-w-2xl space-y-6">
        <PageHeader
          title="Create Shipment"
          description="Register a shipment record before uploading trade documents for verification."
        />

        {error && <AlertBanner tone="fail">{error}</AlertBanner>}

        <SurfaceCard>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="sh-ref" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Reference Number
                </label>
                <input
                  id="sh-ref"
                  {...register("reference_number")}
                  placeholder="DEMO-001"
                  className={INPUT_CLASSES}
                />
                {errors.reference_number && (
                  <p className="text-xs text-[var(--status-fail-text)] mt-1">
                    {errors.reference_number.message}
                  </p>
                )}
              </div>
              <div>
                <label htmlFor="sh-direction" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Direction
                </label>
                <select id="sh-direction" {...register("direction")} className={`${SELECT_CLASSES} w-full`}>
                  <option value="import">Import</option>
                  <option value="export">Export</option>
                </select>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <label htmlFor="sh-exporter" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Exporter Name
                </label>
                <input
                  id="sh-exporter"
                  {...register("exporter_name")}
                  placeholder="HansTech GmbH"
                  className={INPUT_CLASSES}
                />
                {errors.exporter_name && (
                  <p className="text-xs text-[var(--status-fail-text)] mt-1">
                    {errors.exporter_name.message}
                  </p>
                )}
              </div>
              <div>
                <label htmlFor="sh-importer" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Importer Name
                </label>
                <input
                  id="sh-importer"
                  {...register("importer_name")}
                  placeholder="Bharat Precision Imports Pvt Ltd"
                  className={INPUT_CLASSES}
                />
                {errors.importer_name && (
                  <p className="text-xs text-[var(--status-fail-text)] mt-1">
                    {errors.importer_name.message}
                  </p>
                )}
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-4">
              <div>
                <label htmlFor="sh-origin" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Origin Country
                </label>
                <input
                  id="sh-origin"
                  {...register("origin_country")}
                  placeholder="Germany"
                  className={INPUT_CLASSES}
                />
              </div>
              <div>
                <label htmlFor="sh-dest" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Destination Country
                </label>
                <input
                  id="sh-dest"
                  {...register("destination_country")}
                  placeholder="India"
                  className={INPUT_CLASSES}
                />
              </div>
              <div>
                <label htmlFor="sh-date" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Shipment Date
                </label>
                <input
                  id="sh-date"
                  type="date"
                  {...register("shipment_date")}
                  className={INPUT_CLASSES}
                />
              </div>
            </div>

            <div className="grid sm:grid-cols-3 gap-4">
              <div>
                <label htmlFor="sh-mode" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Transport Mode
                </label>
                <select id="sh-mode" {...register("transport_mode")} className={`${SELECT_CLASSES} w-full`}>
                  <option value="sea">Sea</option>
                  <option value="air">Air</option>
                  <option value="road">Road</option>
                  <option value="rail">Rail</option>
                  <option value="multimodal">Multimodal</option>
                </select>
              </div>
              <div>
                <label htmlFor="sh-currency" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Currency
                </label>
                <input
                  id="sh-currency"
                  {...register("currency")}
                  className={`${INPUT_CLASSES} uppercase`}
                />
              </div>
              <div>
                <label htmlFor="sh-container" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                  Container IDs
                </label>
                <input
                  id="sh-container"
                  {...register("container_numbers")}
                  placeholder="MSCU1234567"
                  className={INPUT_CLASSES}
                />
              </div>
            </div>

            <div>
              <label htmlFor="sh-summary" className="block text-sm font-medium text-[var(--text-primary)] mb-1.5">
                Product Summary
              </label>
              <textarea
                id="sh-summary"
                {...register("product_summary")}
                rows={2}
                placeholder="Industrial CNC Bearings & Precision Valves"
                className={INPUT_CLASSES}
              />
            </div>

            <div className="flex justify-end gap-3 pt-2">
              <Button variant="secondary" onClick={() => router.back()}>
                Cancel
              </Button>
              <Button type="submit" disabled={isSubmitting}>
                {isSubmitting ? "Creating..." : "Create Shipment"}
              </Button>
            </div>
          </form>
        </SurfaceCard>
      </div>
    </AppShell>
  );
}
