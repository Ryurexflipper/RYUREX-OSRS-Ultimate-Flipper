import { z } from "zod";

export const AppConfigSchema = z.object({
  remote_api_base_url: z.string().optional(),
  api_connection_enabled: z.boolean().optional(),
  collect_ts_enabled: z.boolean().optional(),
  discord_enabled: z.boolean().optional(),
  dump_alert_channel_id: z.string().optional(),
  discord_price_alerts: z.boolean().optional(),
  notify_potions: z.boolean().optional(),
  potions_value: z.number().optional(),
  notify_saplings: z.boolean().optional(),
  saplings_value: z.number().optional(),
  conversion_alert_cooldown: z.number().optional(),
  min_profit: z.number().optional(),
  min_roi: z.number().optional(),
  bank_gp: z.number().optional(),
}).passthrough();

export const ConfigResponseSchema = z.object({
  config: AppConfigSchema,
});

export type AppConfig = z.infer<typeof AppConfigSchema>;
