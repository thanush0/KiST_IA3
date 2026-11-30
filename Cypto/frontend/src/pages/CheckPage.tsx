import { useParams } from "react-router-dom";
import { CheckAnswer } from "../components/CheckAnswer";
import { PublicLayout } from "../components/Layout";
import { Alert } from "../components/ui";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Opened from the link a merchant shares: /check/<id>. */
export function CheckPage() {
  const { id } = useParams<{ id: string }>();
  return (
    <PublicLayout>
      <div className="mx-auto max-w-2xl">
        {id && UUID.test(id) ? (
          <CheckAnswer checkId={id} next={`/check/${id}`} />
        ) : (
          <Alert>This verification link is not valid.</Alert>
        )}
      </div>
    </PublicLayout>
  );
}
