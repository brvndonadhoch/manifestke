import { Navigate, createBrowserRouter } from "react-router-dom";
import AppShell from "@/components/AppShell";
import EventLayout from "@/components/EventLayout";
import RequireAuth from "@/components/RequireAuth";
import DashboardPage from "@/pages/Dashboard";
import EventsPage from "@/pages/Events";
import HomePage from "@/pages/Home";
import FormBuilderPage from "@/pages/FormBuilder";
import { EventCreatePage, EventDataPage } from "@/pages/EventPages";
import LoginPage from "@/pages/Login";
import ParticipantsPage from "@/pages/Participants";
import { NotFound } from "@/pages/Misc";
import { ForgotPasswordPage, ResetPasswordPage } from "@/pages/PasswordReset";
import RegisterPage from "@/pages/Register";
import SecurityPage from "@/pages/Security";

export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  { path: "/forgot-password", element: <ForgotPasswordPage /> },
  { path: "/reset-password", element: <ResetPasswordPage /> },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppShell />,
        children: [
          { path: "/", element: <HomePage /> },
          { path: "/events", element: <EventsPage /> },
          { path: "/events/new", element: <EventCreatePage /> },
          { path: "/settings/security", element: <SecurityPage /> },
          {
            path: "/events/:id",
            element: <EventLayout />,
            children: [
              { index: true, element: <Navigate to="data" replace /> },
              { path: "data", element: <EventDataPage /> },
              { path: "forms", element: <FormBuilderPage /> },
              { path: "dashboard", element: <DashboardPage /> },
              { path: "participants", element: <ParticipantsPage /> },
            ],
          },
        ],
      },
    ],
  },
  { path: "*", element: <NotFound /> },
]);
