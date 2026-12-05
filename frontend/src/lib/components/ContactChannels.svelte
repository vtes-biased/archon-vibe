<script lang="ts">
  import DiscordContact from "./DiscordContact.svelte";
  import { deobfuscateContact } from "#lib/contact.ts";
  import type { UserListItem } from "#lib/db.ts";

  type Contact = Pick<UserListItem, "contact_email" | "contact_phone" | "phone_is_whatsapp" | "discord_id" | "contact_discord">;
  let { contact }: { contact: Contact } = $props();

  const email = $derived(deobfuscateContact(contact.contact_email));
  const phone = $derived(deobfuscateContact(contact.contact_phone));
</script>

{#if email}
  <a href="mailto:{email}" class="min-h-11 inline-flex items-center text-link hover:text-link-soft">{email}</a>
{/if}
{#if contact.discord_id}
  <DiscordContact discordId={contact.discord_id} username={contact.contact_discord} />
{/if}
{#if phone}
  {#if contact.phone_is_whatsapp}
    <a href="https://wa.me/{phone.replace(/[^0-9]/g, '')}" target="_blank" rel="noopener noreferrer" class="min-h-11 inline-flex items-center text-link hover:text-link-soft">WhatsApp: {phone}</a>
  {:else}
    <span class="min-h-11 inline-flex items-center text-ink">{phone}</span>
  {/if}
{/if}
