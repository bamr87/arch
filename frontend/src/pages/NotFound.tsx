import { Link } from 'react-router';
import { useTitle } from '../lib/hooks';
import { Empty } from '../ui/ui';

export function NotFound() {
  useTitle('Not found');
  return (
    <Empty
      title="There is no page here"
      action={
        <Link to="/" className="text-link underline">
          Go to all models
        </Link>
      }
    >
      The address may be old or mistyped.
    </Empty>
  );
}
