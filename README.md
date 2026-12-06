# Lease miles

A one-page tracker for a leased Polestar: how many miles you've driven
against your lease allowance, and whether you're ahead of or behind an
even pace. A GitHub Action reads the odometer from your Polestar account
twice a day and updates the page.

## Set it up for your own car

1. **Fork this repository** (Fork button, top right). Keep the name `miles`,
   or pick another; the page will live at
   `https://<your-username>.github.io/<repo-name>/`.

2. **Add your Polestar login as secrets.** In your fork go to
   **Settings → Secrets and variables → Actions → New repository secret**
   and add:

   | Name | Value |
   | --- | --- |
   | `POLESTAR_USERNAME` | the email you sign in to the Polestar app with |
   | `POLESTAR_PASSWORD` | your Polestar password |
   | `POLESTAR_VIN` | *optional*: only if your account has more than one car |

   Secrets stay private: they are never shown on the page, in the code, or
   copied to anyone who forks your repository.

3. **Set your lease details** in `config.json` (click the file, then the
   pencil icon to edit it on GitHub):

   ```json
   {
    "lease_start": "2026-09-23",
    "lease_end": "2028-12-23",
    "allowance_miles": 22500,
    "start_odometer_miles": 0
   }
   ```

   - `lease_start`, `lease_end`: dates as `YYYY-MM-DD`
   - `allowance_miles`: total miles allowed over the whole lease
   - `start_odometer_miles`: the odometer reading when you got the car

4. **Turn on Actions.** Forks start with Actions switched off. Open the
   **Actions** tab and click the button to enable workflows (and enable
   "Update mileage" if it asks separately).

5. **Run it once, starting fresh.** In **Actions → Update mileage → Run
   workflow**, tick **"Delete all past readings and start fresh"**, then
   click **Run workflow**. This clears out the previous owner's readings
   and fills in your car's model name and year from your Polestar account.

6. **Turn on the page.** **Settings → Pages → Build and deployment**:
   Source **Deploy from a branch**, branch **main**, folder **/ (root)**.
   After a minute or two the page is live at the address above.

From then on it updates by itself around 8:17 AM and 8:17 PM US Eastern
time. To update right away, use **Run workflow** again (leave the
"start fresh" box unticked).

## Good to know

- **Your mileage is public.** GitHub Pages on a free account requires a
  public repository, so anyone with the link can see the page and the
  readings in `data.js`. Your Polestar login is not exposed.
- **The car pictures don't change.** The images in `car/web/` are of the
  original owner's car (a Polestar 4). The Action doesn't replace them.
  To show your own car, swap in your own images with the same file names.
- **If an update fails**, the page shows a warning and keeps the last
  good reading, and GitHub marks the run as failed (you'll usually get an
  email). Open the run in the Actions tab and look at the
  "Read odometer and update data.js" step for the reason. Common causes:
  a changed password, or a Polestar account protected by two-factor
  sign-in, which this can't get past.
- **Changing lease details later:** edit `config.json`; the page picks
  up the change at the next update (or use Run workflow).
- The Polestar connection uses
  [pypolestar](https://pypi.org/project/pypolestar/), an unofficial,
  community-maintained library. If Polestar changes its app, updates may
  stop until that library catches up.
