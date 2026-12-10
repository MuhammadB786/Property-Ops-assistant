"use client";

import AppShell, { Page, PageTitle, useMe } from "@/components/AppShell";
import { UploadForm } from "@/components/UploadForm";
import { DeniedState } from "@/components/ui/states";

function UploadInner() {
  const me = useMe();
  return (
    <Page>
      <PageTitle
        title="Upload a document"
        subtitle="It's split into sections and searchable as soon as it's saved. Older versions are kept but never used in answers."
      />
      <div className="mt-8 max-w-3xl">
        {me.can_upload ? (
          <div className="rounded-panel border border-line bg-surface p-6 shadow-raised md:p-8">
            <UploadForm />
          </div>
        ) : (
          <DeniedState
            title="Managers add documents"
            body="Staff logins can ask questions and read every document they're allowed to. To add or update one, ask a manager for your property."
          />
        )}
      </div>
    </Page>
  );
}

export default function UploadPage() {
  return (
    <AppShell>
      <UploadInner />
    </AppShell>
  );
}
