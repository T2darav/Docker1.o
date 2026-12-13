export function FormError({ message }: { message: string | null }) {
  return (
    <p role="alert" className="error">
      {message}
    </p>
  );
}
