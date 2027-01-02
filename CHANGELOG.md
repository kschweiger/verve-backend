<!-- insertion marker -->
<a name="2.7.0"></a>

## [2.7.0](https://github.com/kschweiger/verve-backend/compare/2.6.1...2.7.0) (2027-01-02)

### Features

- **activity:** sub-type specific auto naming (#324) ([a6edee8](https://github.com/kschweiger/verve-backend/commit/a6edee8950d63d80aafdffca7b62cdfcff2e3ed6))

### Bug Fixes

- **statistics:** handle ISO year boundaries in activity grid (#325) ([d1b70d9](https://github.com/kschweiger/verve-backend/commit/d1b70d98a2ce7ca6bd4cb685290072d01b0a2ebd))

<a name="2.6.1"></a>

## [2.6.1](https://github.com/kschweiger/verve-backend/compare/2.6.0...2.6.1) (2026-12-13)

### Code Refactoring

- **activity:** verve files from iso exporter use automatic naming (#310) ([2f8bdc0](https://github.com/kschweiger/verve-backend/commit/2f8bdc029e015577ac4a740648116d8fa118df27))

<a name="2.6.0"></a>

## [2.6.0](https://github.com/kschweiger/verve-backend/compare/2.5.1...2.6.0) (2026-12-12)

### Features

- **activity:** add optional descriptions (#309) ([1da29df](https://github.com/kschweiger/verve-backend/commit/1da29dfeba163f56d002d3f80cc094b10664f300))

<a name="2.5.1"></a>

## [2.5.1](https://github.com/kschweiger/verve-backend/compare/2.5.0...2.5.1) (2026-12-07)

<a name="2.5.0"></a>

## [2.5.0](https://github.com/kschweiger/verve-backend/compare/2.4.0...2.5.0) (2026-12-02)

### Features

- add personal and exercise measurements (#298) ([16ffe74](https://github.com/kschweiger/verve-backend/commit/16ffe74e1237ff8bd74551961847c1063a90b77d))

<a name="2.4.0"></a>

## [2.4.0](https://github.com/kschweiger/verve-backend/compare/2.3.0...2.4.0) (2026-11-24)

### Features

- localize type resolution (#293) ([f47b59f](https://github.com/kschweiger/verve-backend/commit/f47b59f103a8d6e36a141fc9c121176e6319b3f7))
- **users:** add route to update locale setting (#291) ([06973a0](https://github.com/kschweiger/verve-backend/commit/06973a00e99ba6f9bc67e9bebc025d8bf4a993f1))

<a name="2.3.0"></a>

## [2.3.0](https://github.com/kschweiger/verve-backend/compare/2.2.0...2.3.0) (2026-11-22)

### Features

- exercise catalog and improved strength workout tracking (#285) ([458bd99](https://github.com/kschweiger/verve-backend/commit/458bd99bab11e709c6f4390df919a82ca21239b8))
- **goals:** add active-day aggregation (#279) ([6421934](https://github.com/kschweiger/verve-backend/commit/642193455dbe4ef2f740387e3c5754d8cda68bb0))
- add route to check if an activity is exportable (#278) ([96f945d](https://github.com/kschweiger/verve-backend/commit/96f945de4c24b5a96862b7d837ec7eb114802c0b))

<a name="2.2.0"></a>

## [2.2.0](https://github.com/kschweiger/verve-backend/compare/2.1.0...2.2.0) (2026-11-13)

### Features

- add activity export route (#277) ([e2f0e3b](https://github.com/kschweiger/verve-backend/commit/e2f0e3b77b97c2af75dfa5869a31307aecf07179))

<a name="2.1.0"></a>

## [2.1.0](https://github.com/kschweiger/verve-backend/compare/2.0.0...2.1.0) (2026-10-20)

### Features

- **geojson:** enforce swimming metadata 1.0 contract ([1eabbda](https://github.com/kschweiger/verve-backend/commit/1eabbda60e6a118732c91163ad46f12b51d7d3f7))
- **geojson:** store cadence as RPM and convert activity responses ([e5fed67](https://github.com/kschweiger/verve-backend/commit/e5fed677e8443311771fa0648e498393be2ba5f1))
- **geojson:** convert Verve elevations at file boundaries ([421827d](https://github.com/kschweiger/verve-backend/commit/421827d6afc3c9834137efa1fe2eff3b2cd4468f))
- **geojson:** add Python EGM2008 elevation conversion ([f0888a9](https://github.com/kschweiger/verve-backend/commit/f0888a9b9f1ee5314047728a9055e9f9bafac9d5))
- **user:** admin user can list other users ([e9778a6](https://github.com/kschweiger/verve-backend/commit/e9778a674b0bbce1a1c99b9a51774f2d0cb4b7ef))
- **user:** add is_admin flag ([3609545](https://github.com/kschweiger/verve-backend/commit/360954549987cd43fba690bfdb1c9572cc91ec53))

### Bug Fixes

- **geojson:** preserve sample aliases during reprocessing ([1425adf](https://github.com/kschweiger/verve-backend/commit/1425adf5bbfc527196a3ac4fbb814aebb96d405a))
- **geojson:** preserve Verve imports and summaries ([1e0ba91](https://github.com/kschweiger/verve-backend/commit/1e0ba91dc489dea872ed84af7857e9aaeeea49f3))
- **geojson:** require offsets on core file timestamps ([e14e27e](https://github.com/kschweiger/verve-backend/commit/e14e27ed13c2b30a167c163c5128214fb34d3700))
- **geojson:** enforce geometry and sample array requirements ([85f7874](https://github.com/kschweiger/verve-backend/commit/85f7874d6e65c0ce3d0e3cf51b7b95d96eb4fdcc))
- **geojson:** convert speed summaries at the file boundary ([0f02abc](https://github.com/kschweiger/verve-backend/commit/0f02abc45f7a82e8345c7804d1f2d45a3439092c))

<a name="2.0.0"></a>

## [2.0.0](https://github.com/kschweiger/verve-backend/compare/1.16.2...2.0.0) (2026-10-09)

### Features

- make backend timezone aware (#242) ([fdc01b4](https://github.com/kschweiger/verve-backend/commit/fdc01b466cedf020c442580de86238c8c5f71efa))
- **equipment:** add patch and delete routes (#232) ([e03d5ec](https://github.com/kschweiger/verve-backend/commit/e03d5ecd5dd4ad3858a75bfdf855084df79bd218))
- **track:** clear extension route (#229) ([dbc4fad](https://github.com/kschweiger/verve-backend/commit/dbc4fad58b6851701f75fa500c707c0fc0e3f149))

### Code Refactoring

- consitent route names with underscore (#246) ([ae67131](https://github.com/kschweiger/verve-backend/commit/ae671318fb3f34673661b5e7a314f9b490aa2d6a))
- fix all ty errors ([7f8e9e4](https://github.com/kschweiger/verve-backend/commit/7f8e9e4537eec91e33819452eef90f42960ea4ad))

<a name="1.16.2"></a>

## [1.16.2](https://github.com/kschweiger/verve-backend/compare/1.16.1...1.16.2) (2026-08-31)

### Bug Fixes

- **search:**  Better results for short inputs (#221) ([4e4eef2](https://github.com/kschweiger/verve-backend/commit/4e4eef2c932e9c64c59689ebfe5170e8c19a1971))

<a name="1.16.1"></a>

## [1.16.1](https://github.com/kschweiger/verve-backend/compare/1.16.0...1.16.1) (2026-08-11)

<a name="1.16.0"></a>

## [1.16.0](https://github.com/kschweiger/verve-backend/compare/1.15.0...1.16.0) (2026-07-08)

### Bug Fixes

- resolve issue with moving duration in stationary activities (#187) ([4a88029](https://github.com/kschweiger/verve-backend/commit/4a8802921d0c8a81906d0c72e5fb57a8139343f2))

### Code Refactoring

- Add effective duration to stats responses (#189) ([c4031f8](https://github.com/kschweiger/verve-backend/commit/c4031f899ac215c4531db882b7f7f687e414e362))

<a name="1.15.0"></a>

## [1.15.0](https://github.com/kschweiger/verve-backend/compare/1.14.0...1.15.0) (2026-07-01)

### Features

- activity collections (#181) ([8bcd66d](https://github.com/kschweiger/verve-backend/commit/8bcd66dae7e43cd3137a40c5230f325a30965480))

<a name="1.14.0"></a>

## [1.14.0](https://github.com/kschweiger/verve-backend/compare/1.13.0...1.14.0) (2026-06-19)

### Features

- **UserSettings:** add records settings ([5cf32f1](https://github.com/kschweiger/verve-backend/commit/5cf32f1bb5518d26e96851cb08363d04cb083aea))

<a name="1.13.0"></a>

## [1.13.0](https://github.com/kschweiger/verve-backend/compare/1.12.1...1.13.0) (2026-06-19)

### Features

- add type_id param to highlights/ and highlights/metric routes ([e3ed800](https://github.com/kschweiger/verve-backend/commit/e3ed8007971126f0af3a7e296490a7cfa8bc931e))

<a name="1.12.1"></a>

## [1.12.1](https://github.com/kschweiger/verve-backend/compare/1.12.0...1.12.1) (2026-06-18)

### Bug Fixes

- add rls policy to tokens ([ed0a4e6](https://github.com/kschweiger/verve-backend/commit/ed0a4e65b171b9c4c25a0400da55113dfe69b17b))

<a name="1.12.0"></a>

## [1.12.0](https://github.com/kschweiger/verve-backend/compare/1.11.0...1.12.0) (2026-06-17)

### Features

- add password reset mechanism (#172) ([49c4378](https://github.com/kschweiger/verve-backend/commit/49c4378dd1606c30657a928cdc0f4afc5afd8c62))
- add activity grid endpoint (#170) ([e976c91](https://github.com/kschweiger/verve-backend/commit/e976c912194b31fe262192a0c61457f9005c9856))

### Code Refactoring

- migrate hashing to pwdlib (#173) ([94ff799](https://github.com/kschweiger/verve-backend/commit/94ff799320f534559320c9f14f362df3db2bf67f))

<a name="1.11.0"></a>

## [1.11.0](https://github.com/kschweiger/verve-backend/compare/1.10.1...1.11.0) (2026-06-02)

### Features

- rework SwimMetaData object and add types swim meta data to verve file schema (#159) ([0478ef1](https://github.com/kschweiger/verve-backend/commit/0478ef11b88e745fc8baad39d3afc488c490d1ac))

### Bug Fixes

- replace deprecated HTTP status code constant ([de67e1c](https://github.com/kschweiger/verve-backend/commit/de67e1c660a4d06252c8e8391a21c623c5bf0da0))

<a name="1.10.1"></a>

## [1.10.1](https://github.com/kschweiger/verve-backend/compare/1.10.0...1.10.1) (2026-05-01)

### Bug Fixes

- add public URL prefix for S3 presigned URLs ([9d2946d](https://github.com/kschweiger/verve-backend/commit/9d2946d7be3d9f8ea61a2f13dd2e9e899dd90176))

<a name="1.10.0"></a>

## [1.10.0](https://github.com/kschweiger/verve-backend/compare/1.9.0...1.10.0) (2026-04-30)

### Features

- virtual segments (#144) ([be7d1dd](https://github.com/kschweiger/verve-backend/commit/be7d1ddf4e802d0b55315ec683bdb2012d00ca3b))

<a name="1.9.0"></a>

## [1.9.0](https://github.com/kschweiger/verve-backend/compare/1.8.1...1.9.0) (2026-04-07)

### Features

- **tag:** add route to remove tag from category ([35452b2](https://github.com/kschweiger/verve-backend/commit/35452b2373b5e166b1f6162cab9d158baa3aba3e))
- **tag:** add route to get all tags and categories for a user ([0c62897](https://github.com/kschweiger/verve-backend/commit/0c62897bbd2a547814bb3b1b7d95c9a50e5fcadf))
- **activity:** add route to remove tag from activity ([4dccee6](https://github.com/kschweiger/verve-backend/commit/4dccee6c91f2edbe39821277155fb429a35b59d7))

### Code Refactoring

- **activity:** return tags with ActivityPublic ([c78cd9a](https://github.com/kschweiger/verve-backend/commit/c78cd9ad3e2f041ff07f83e18c01c5f76a00a7fb))

<a name="1.8.1"></a>

## [1.8.1](https://github.com/kschweiger/verve-backend/compare/1.8.0...1.8.1) (2026-04-03)

### Bug Fixes

- **deps:** fix rls session user setting ([eee2944](https://github.com/kschweiger/verve-backend/commit/eee2944501190981511796a17b1f119ab56b8221))

<a name="1.8.0"></a>

## [1.8.0](https://github.com/kschweiger/verve-backend/compare/1.7.0...1.8.0) (2026-03-23)

### Features

- **location:** add route for querying locations by name  (#104) ([fc321be](https://github.com/kschweiger/verve-backend/commit/fc321be5f202ea940197f66d3a62d24abd07bd61))
- Add admin routes and implement endpoint for recalculating highlights (#41) ([c58fcef](https://github.com/kschweiger/verve-backend/commit/c58fcefb2934e22e3157749e934e699000c884d9))
- add activity tagging system (#94) ([72038ab](https://github.com/kschweiger/verve-backend/commit/72038ab3da2d1ea6fc3cc904ea677c0d05fe73f3))

### Bug Fixes

- **highlights:** Fix issues with calculating time based highlights longer than the track (#40) ([fa69f71](https://github.com/kschweiger/verve-backend/commit/fa69f711ef863d1acfdc9dd2d26b90418649c0b8))

### Code Refactoring

- replace tuple with PhraseCandidate model ([c8d6ae7](https://github.com/kschweiger/verve-backend/commit/c8d6ae7cf348cd84a3d755d9e8fbfc6023dc49b8))
- update to python 3.14 and make engine a singleton ([6b8d5cc](https://github.com/kschweiger/verve-backend/commit/6b8d5cc7e69bf8cca702c7bd3abedccf57787f11))

<a name="1.7.0"></a>

## [1.7.0](https://github.com/kschweiger/verve-backend/compare/1.6.2...1.7.0) (2026-02-22)

### Features

- 🏋️ add location/activity filtering for activity-location mapping (#65) ([83d8466](https://github.com/kschweiger/verve-backend/commit/83d846610cec0a6900440b89c7857a81ad6641bc))

<a name="1.6.2"></a>

## [1.6.2](https://github.com/kschweiger/verve-backend/compare/1.6.1...1.6.2) (2026-02-16)

### Bug Fixes

- 🔗 Include manual links in all location-activity queries ([abbf669](https://github.com/kschweiger/verve-backend/commit/abbf669767dca7e418d05214aee1ddfee8b1d2bb))

### Code Refactoring

- ⚙️ Externalize location match radius to settings ([dcde7ea](https://github.com/kschweiger/verve-backend/commit/dcde7eacf0db9843454784b4f8937b1aab92305d))

<a name="1.6.1"></a>

## [1.6.1](https://github.com/kschweiger/verve-backend/compare/1.6.0...1.6.1) (2026-02-08)

### Bug Fixes

- Add user_id to access logger ([a56ce98](https://github.com/kschweiger/verve-backend/commit/a56ce98465ab3aad60e6bf02c101a1ab343ad408))

<a name="1.6.0"></a>

## [1.6.0](https://github.com/kschweiger/verve-backend/compare/1.5.1...1.6.0) (2026-02-03)

### Features

- Add RLS varification to container run script (#37) ([1b6b211](https://github.com/kschweiger/verve-backend/commit/1b6b211aab55a4786e3e0253282a9f83d31a3e6e))
- 🏃 Add duration, moving_duration, and distance to activity updates (#39) ([8a85906](https://github.com/kschweiger/verve-backend/commit/8a85906889575549cbbc7c98fdcb0a3c722aec91))
- 🏷️ add location type system and location-activity associations (#38) ([972c97d](https://github.com/kschweiger/verve-backend/commit/972c97d41ba75d5b6e3d7fa67111dd67c7c0eee3))

### Bug Fixes

- **resolver:** Duplicate Operation ID UserWarning from fastapi ([4ce17db](https://github.com/kschweiger/verve-backend/commit/4ce17db5772aaa8ddd6bf0df02ec6aeddac43a8e))

### Code Refactoring

- 🔄 migrate logging to structlog with async improvements (#36) ([70eb041](https://github.com/kschweiger/verve-backend/commit/70eb04168f8510dd520497f4c912644bc394c4f2))

<a name="1.5.1"></a>

## [1.5.1](https://github.com/kschweiger/verve-backend/compare/1.5.0...1.5.1) (2026-01-26)

### Bug Fixes

- 🔧 Replace hardcoded Redis URLs with config settings ([15c792c](https://github.com/kschweiger/verve-backend/commit/15c792cf2b610badccc0bd9cdb4cc2917ebffd05))

<a name="1.5.0"></a>

## [1.5.0](https://github.com/kschweiger/verve-backend/compare/1.4.0...1.5.0) (2026-01-24)

### Code Refactoring

- **docker:** Add database migration and admin creation to run.sh also resetting alembic ([1baa24d](https://github.com/kschweiger/verve-backend/commit/1baa24d1c71479d9af679e4a8fbe799d3d0acaa6))

<a name="1.4.0"></a>

## [1.4.0](https://github.com/kschweiger/verve-backend/compare/1.3.1...1.4.0) (2026-01-24)

### Features

- **activities:** Add climing activity_type ([f0246a4](https://github.com/kschweiger/verve-backend/commit/f0246a445cd8ecfc691442221b04c5a0ec051f84))

### Bug Fixes

- **schema:** Add conversion from external distance unit (m) to internal on (km) ([bcd735f](https://github.com/kschweiger/verve-backend/commit/bcd735ff944ebf3b603e00e9c74cb9a1737f7d3f))
- **heatmap:** Discard points with NULL geography ([aa473f4](https://github.com/kschweiger/verve-backend/commit/aa473f41550abfc347f4301f75ebd8ee26972f02))

### Code Refactoring

- **db:** Move from schema to database isolation ([8aa6fd0](https://github.com/kschweiger/verve-backend/commit/8aa6fd005c0261a4e8ebe513e94daecf073d160e))

<a name="1.3.1"></a>

## [1.3.1](https://github.com/kschweiger/verve-backend/compare/1.3.0...1.3.1) (2026-01-16)

### Bug Fixes

- Solve issues with None latitude and longitude ([362a66d](https://github.com/kschweiger/verve-backend/commit/362a66d37ecfadcb8491ac380a33f923596f2ede))
- 🛡️ Handle Verve file activities without geographic data ([cdf9538](https://github.com/kschweiger/verve-backend/commit/cdf9538f9768c49fde1d03f5375506036e97a88e))

<a name="1.3.0"></a>

## [1.3.0](https://github.com/kschweiger/verve-backend/compare/1.2.0...1.3.0) (2026-01-15)

### Features

- 🗺️ Add GeoJSON import and Verve file format support (#31) ([f5e7f9e](https://github.com/kschweiger/verve-backend/commit/f5e7f9ecc741fb8c7454e8d0b904408cf486913b))
- ✨ Add admin user role and user creation endpoint 🔐 (#29) ([7f41c61](https://github.com/kschweiger/verve-backend/commit/7f41c61297e70ac1c883239b9aa57e31d907a2df))

<a name="1.2.0"></a>

## [1.2.0](https://github.com/kschweiger/verve-backend/compare/1.1.0...1.2.0) (2025-12-31)

### Features

- ✨ add PATCH endpoint for heatmap settings management ([c3d97ab](https://github.com/kschweiger/verve-backend/commit/c3d97ab25f09cb8522731398b20aafdb62382429))
- 🗺️ add heatmap activity type filtering based on user settings ([9587ffc](https://github.com/kschweiger/verve-backend/commit/9587ffc29b1e52553466820f8a5203b8564e6ef7))

### Code Refactoring

- **calendar:** ✨ add detailed activity items to calendar days ([4bd3ec4](https://github.com/kschweiger/verve-backend/commit/4bd3ec42f8ccf45af928ea24dba7fe2c0e667d04))

<a name="1.1.0"></a>

## [1.1.0](https://github.com/kschweiger/verve-backend/compare/1.0.0...1.1.0) (2025-12-29)

### Features

- 📊 expose speed calculation in track data API ([1180c18](https://github.com/kschweiger/verve-backend/commit/1180c188358f49c067eb479b7d4c97f1fea43fdd))

### Bug Fixes

- **statistics:** Fix issues with optional distance in year and week endpoints ([85d90df](https://github.com/kschweiger/verve-backend/commit/85d90df233c3f16dedf6d49c68113d314653c803))

<a name="1.0.0"></a>

## [1.0.0](https://github.com/kschweiger/verve-backend/compare/4e2c077fa2a0a57f1fcd5587757013e4a22e5589...1.0.0) (2025-12-26)

### Features

- 🗄️ add alembic migrations (#26) ([497112f](https://github.com/kschweiger/verve-backend/commit/497112f612ae7e32eef1581b5bb3f39059242229))
- 📏 Make distance optional for non-distance-based activities (#8) ([5293716](https://github.com/kschweiger/verve-backend/commit/5293716cd7412f790c8ff8db3fba86616b3cb779))
- 🌍 Add location-based goals and activity tracking with geospatial queries (#24) ([29ab419](https://github.com/kschweiger/verve-backend/commit/29ab419c7336dfc4a9dd60a7690c40413dc0b81f))
- **activity:** implement delete route for activities (#18) ([e1784cb](https://github.com/kschweiger/verve-backend/commit/e1784cb901fe3079ea47f772ada13718a041573b))
- ♻️ extract and expand media management routes 📸 ([3149654](https://github.com/kschweiger/verve-backend/commit/3149654130f3447dd014ac2cff8bd66f796ac9a0))
- add route to get all equipment sets of a user ([7a9477d](https://github.com/kschweiger/verve-backend/commit/7a9477dbe1b9d3a4395580c22ba7d561d2acfb9c))
- ✨ add support for weekly goals with ISO week numbering ([53c047c](https://github.com/kschweiger/verve-backend/commit/53c047c864f2785acb7b4baf1c06682e1c649a03))
- **setup_db:** Generate admin user when setting up database ([e4d540e](https://github.com/kschweiger/verve-backend/commit/e4d540e2166b274b3336b36ff0c7e4a26150c6ee))
- 🎯 Improve goals (#15) ([348049c](https://github.com/kschweiger/verve-backend/commit/348049c27134a69154354a26031244aa850cfb84))
- ✨ implement equipment set management and default equipment assignment (#13) ([4fd644c](https://github.com/kschweiger/verve-backend/commit/4fd644c87ad2c4d6c569bfa3386f399965b48e26))
- Implement route for aggregating activities in a month (#10) ([d072bb2](https://github.com/kschweiger/verve-backend/commit/d072bb28192d8415e932a82692f404fa4d2b74ef))
- Add rust style Result object to enable error propagation from crud methods to routes ([3adb9f2](https://github.com/kschweiger/verve-backend/commit/3adb9f29ba7543f24e79f6289adb34a108e71457))
- Add swimming activity type and automatic metadata validation with target-based model discovery (#9) ([017893b](https://github.com/kschweiger/verve-backend/commit/017893b0d3938f56f21bf3c862bc7b5c128b2416))
- **highlights:** Add route that returns all possible highlight metics ([b68decf](https://github.com/kschweiger/verve-backend/commit/b68decf9013d13a517cbaedf20ba6bac3802870f))
- ✨ Add Celery task processing & activity highlights system (#6) ([cfde41f](https://github.com/kschweiger/verve-backend/commit/cfde41f155d548c4831d3b101d18026cb36e8e74))
- ✨ Add equipment management and standardize API responses 🔧 ([6130939](https://github.com/kschweiger/verve-backend/commit/6130939e2a6fb80b3054c119c5cbf403c9444410))
- ⚙️ Add equipment management with activity associations ([9f3a623](https://github.com/kschweiger/verve-backend/commit/9f3a6233290ee59a448313ce8f318cb053856368))
- 🔐 add password change endpoint with validation ([19237a5](https://github.com/kschweiger/verve-backend/commit/19237a59c3974c6ab1d23addcf8dca91cc5fe7b9))
- ✨ add user settings management and activity type defaults 🎯 ([cf63812](https://github.com/kschweiger/verve-backend/commit/cf63812c0cb687fbd031ae67994f023cbf0c612c))
- Implement per-day week statistics ([1dafe12](https://github.com/kschweiger/verve-backend/commit/1dafe129de833dd0d0e973a2a5898903ea4ce8c7))
- Add route to update some activity values ([adc3ab2](https://github.com/kschweiger/verve-backend/commit/adc3ab273c655dd1576f0d70d9f85610ce7bded2))
- Implement year statistics endpoint with activity aggregations 📊 ([caf0906](https://github.com/kschweiger/verve-backend/commit/caf09062717f20d323b8e3dee712052cc3e4d34e))
- add 🌍 localized activity names with automatic generation ([e7e631f](https://github.com/kschweiger/verve-backend/commit/e7e631f5f1586362f166b3f4ba32e804d473a739))
- Add route to retrieve track data for a given activity ([e6b3f4a](https://github.com/kschweiger/verve-backend/commit/e6b3f4a925579e6e8a8fd9578ff8eb8a336e49a1))
- **get_activities:** Add pagination, year/month and type filter (#1) ([e60dbfa](https://github.com/kschweiger/verve-backend/commit/e60dbfa99915ae82db76ee99e8c693e59699f309))
- Add router collection endpoints used to resolve data. First endpoints resolves all activity types and sub_types ([8a5296f](https://github.com/kschweiger/verve-backend/commit/8a5296f36b0ffa61e800d21514c29132a155a5a5))
- Add CORSMiddleware for frontend ([d8c53fa](https://github.com/kschweiger/verve-backend/commit/d8c53fa7505c300ee85ed5eeb2e0dedb0f4fdc03))
- Added route that creates activity based on track ([3fae78d](https://github.com/kschweiger/verve-backend/commit/3fae78d72c8d5b7ea1b8ca6cf1bf0d413946fbbd))
- Add user settings table ([c4fe58f](https://github.com/kschweiger/verve-backend/commit/c4fe58f0b6c446747d111cb95ada3ffa126bcac5))
- Add route to upload images for activities; Define route Tags with enum ([1408de8](https://github.com/kschweiger/verve-backend/commit/1408de823d4604ae2659207b7ab8270f0260bac3))
- Add integration with boto3 compatible object store; Raw track data is save to object store ([34ff27d](https://github.com/kschweiger/verve-backend/commit/34ff27df1527d7a28a9ea0567c83cf69f8a0245b))
- Added postgis based track points to model; Added route to insert gpx and fit files; Added heatmap ([a1567c8](https://github.com/kschweiger/verve-backend/commit/a1567c8d5ad163c4414855d902d7174ba7caed4a))
- Add activities and RLS implementation for user data management ([08fd224](https://github.com/kschweiger/verve-backend/commit/08fd224fea3036f3f0b8af590164a441f2f51345))

### Bug Fixes

- **crud:** avg/max velocity, power, and heartrate are set correctly in update_activity_with_track_data (#25) ([af5e81f](https://github.com/kschweiger/verve-backend/commit/af5e81f0fa8c7577f14bb71f5327e5f8c112214c))
- **meta_data:** fix typo in LapData ([2dff06f](https://github.com/kschweiger/verve-backend/commit/2dff06f3511729ffd278a4a68f1475f33673f531))
- **goal:** Add week filter to get goals ([c02fd0b](https://github.com/kschweiger/verve-backend/commit/c02fd0b7a64a9d7fed9cbe98b596ca40f225eac2))
- **statistics:** Increase max_length to 6 for CalendarResponse ([56536b5](https://github.com/kschweiger/verve-backend/commit/56536b505ba28740f00e1ce407495e45321621d3))
- Set bucket name based on configuration ([dfcfa02](https://github.com/kschweiger/verve-backend/commit/dfcfa028cac0b49ee71ac499b8d83d4f2fdef0d2))
- **create_auto_activity:** Add name to response ([47586f9](https://github.com/kschweiger/verve-backend/commit/47586f9ef9057a2a82f7ef3356a42a3fa8c80f66))
- **get_activities:** Add order to returned activities ([8089adc](https://github.com/kschweiger/verve-backend/commit/8089adc8bb579c6056ba5535d98bef8b8e0f7d42))

### Code Refactoring

- **logging:** rework logging setupa (#23) ([80c1476](https://github.com/kschweiger/verve-backend/commit/80c1476841b0d87ab0ca5383460c6a466ba2ce7e))
- 🔄 extract object store deletion logic into reusable utility ([fa8ee05](https://github.com/kschweiger/verve-backend/commit/fa8ee05fdf6aa4e4e99c6e35c4bfaf266559c55c))
- Route for creating activity now uses method in curd module ([eb77cfa](https://github.com/kschweiger/verve-backend/commit/eb77cfad6b0e15a94d06b7a97143a6f8a3bda64c))
- **meta_data:** Use enum for swim styles ([c065c20](https://github.com/kschweiger/verve-backend/commit/c065c20794a1b940d9ae626c7e55063bbc9fb688))
- **EquipmentType:** Add Hometrainer type ([2a69e76](https://github.com/kschweiger/verve-backend/commit/2a69e760d8e7865642e46891c20a71136931de5f))
- **get_weekly_stats:** Add information about subtype and add raw pie chart data per sub_type ([04e3840](https://github.com/kschweiger/verve-backend/commit/04e384067592e11d52a5cc75b1a67860ec54cef6))
- Move activity name to main Activity object ([153e71f](https://github.com/kschweiger/verve-backend/commit/153e71f9f14e75085f158588ab903cd96d40444b))
- **heatmap:** Move query to resource ([ccd4950](https://github.com/kschweiger/verve-backend/commit/ccd49504bab775e90c77ce045382eaaa3f08037e))
- **heatmap:** Move heatmap endpoint to different path and router ([ebda8c2](https://github.com/kschweiger/verve-backend/commit/ebda8c2f01a3d053be7b9d42f977107a07e6e8a5))
- Add max metrics to activity ([5d37a48](https://github.com/kschweiger/verve-backend/commit/5d37a48fd8843a1928aa41ed3cb3082722761444))
- Setup testing and minor refactorings ([3b6df2a](https://github.com/kschweiger/verve-backend/commit/3b6df2a2e43c2f9fcc0f660718d11ea28e234504))
- ActivityType can be set in auto activity creation route ([d9c5988](https://github.com/kschweiger/verve-backend/commit/d9c5988ecb1c51d1d5a4ce3291398869c2f8a239))
