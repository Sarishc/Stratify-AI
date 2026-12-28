const WORDS: Record<string, string> = {
  "accounting.broken": "An accounting connection stopped working", "accounting.connected": "Connected an accounting system", "accounting.disconnected": "Disconnected an accounting system",
  "accounting.failed": "Could not send the document to accounting", "accounting.requested": "Asked to send the document to accounting", "accounting.send_approved": "Asked to send earlier approved documents to accounting",
  "accounting.sent": "Sent the document to accounting", "accounting.updated": "Changed an accounting connection",
  "api_key.created": "Created an API key", "api_key.revoked": "Revoked an API key", "billing.checkout_started": "Opened checkout",
  "billing.subscription_changed": "Subscription changed", "custom_field.created": "Added a custom field", "custom_field.deleted": "Removed a custom field",
  "document.approved": "Approved the document", "document.assigned": "Changed who the document is assigned to", "document.checked": "Checks run",
  "document.corrected": "Corrected values", "document.deleted": "Deleted a document", "document.downloaded": "Downloaded the original",
  "document.expired": "Deleted a document at the end of its retention period", "document.failed": "The document could not be read",
  "document.processed": "Document read", "document.rejected": "Rejected the document", "document.reopened": "Reopened the document",
  "document.reprocessed": "Asked for a new reading", "document.uploaded": "Uploaded the document", "documents.exported": "Exported documents",
  "organization.exported": "Downloaded everything", "member.invitation_revoked": "Withdrew an invitation", "member.invited": "Invited someone", "member.joined": "Joined the organization",
  "member.left": "Left the organization", "member.removed": "Removed a member", "member.role_changed": "Changed a member's role",
  "organization.created": "Created the organization", "settings.updated": "Changed settings", "webhook.created": "Added a webhook", "webhook.deleted": "Removed a webhook",
};
export const describe = (action: string) => WORDS[action] ?? action.replace(/[._]/g, " ").replace(/^./, (c) => c.toUpperCase());
