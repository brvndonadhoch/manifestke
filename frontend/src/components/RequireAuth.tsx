import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useMe } from "@/lib/queries";
import { Spinner } from "./ui/misc";

export default function RequireAuth() {
  const { data: me, isLoading, isError } = useMe();
  const location = useLocation();
  if (isLoading) return <Spinner />;
  if (isError) return <p className="p-8 text-center text-sm">Cannot reach the server. Is the API running?</p>;
  if (!me) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return <Outlet />;
}
