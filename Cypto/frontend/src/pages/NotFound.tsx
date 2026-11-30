import { Compass } from "lucide-react";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/ui";

export function NotFound() {
  return (
    <EmptyState
      icon={<Compass className="h-6 w-6" />}
      title="Page not found"
      action={
        <Link to="/" className="text-sm font-medium text-brand-700 hover:text-brand-800">
          Back to home
        </Link>
      }
    >
      The page you are looking for does not exist or has moved.
    </EmptyState>
  );
}
