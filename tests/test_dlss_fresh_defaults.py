"""Current AIO defaults and old lease compatibility; pure bytes, no runtime."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import texturequest_dlss as settings


class FreshDLSSDefaults(unittest.TestCase):
    def test_fresh_current_profile_starts_all_three_features_off_and_restores_exactly(self):
        raw = b'\xef\xbb\xbf; user note\r\n[USER]\r\nKeep=unchanged'
        after, lease = settings.prepare_dlss_config(raw, profile='aio2')
        self.assertEqual(lease['schema'], settings.AIO_V3_SCHEMA)
        for key in ('NeuralRendering', 'FrameGeneration', 'ManagedSrEnabled'):
            self.assertIn((key + '=0\r\n').encode(), after)
        self.assertIn(b'Enabled=1\r\n', after)
        self.assertEqual(len(settings.AIO2_VALUES), 19)
        self.assertEqual(settings.restore_dlss_config(after, lease), (raw, ()))

    def test_explicit_on_off_values_and_current_user_combination_survive_refresh(self):
        for nr, fg, sr in ((1, 1, 0), (0, 0, 1), (1, 0, 1), (0, 1, 0)):
            with self.subTest(nr=nr, fg=fg, sr=sr):
                raw = ('[Standalone.DLSSNR]\r\n'
                       f'NeuralRendering = {nr} ; keep NR\r\n'
                       f'FrameGeneration={fg}\r\nManagedSrEnabled = {sr} ; keep SR\r\n'
                       'SourceResolutionOverride=2\r\nManagedSrMode=4\r\nManagedFrameMultiplier=3\r\n').encode()
                after, lease = settings.prepare_dlss_config(raw, profile='aio2')
                for line in raw.splitlines(keepends=True):
                    self.assertIn(line, after)
                owned = {row['key'] for row in lease['changes']}
                self.assertFalse(owned & {'NeuralRendering', 'FrameGeneration', 'ManagedSrEnabled',
                                          'SourceResolutionOverride'})
                again, repeated = settings.prepare_dlss_config(after, profile='aio2')
                self.assertEqual(again, after); self.assertEqual(repeated['changes'], [])
                self.assertEqual(settings.restore_dlss_config(after, lease), (raw, ()))

    def test_partial_controls_only_fill_missing_defaults(self):
        raw = b'[Standalone.DLSSNR]\nNeuralRendering=1\nManagedSrEnabled=0\nUser=keep\n'
        after, lease = settings.prepare_dlss_config(raw, profile='aio2')
        self.assertIn(b'NeuralRendering=1\n', after)
        self.assertIn(b'ManagedSrEnabled=0\n', after)
        self.assertIn(b'FrameGeneration=0\n', after)
        owned = {row['key'] for row in lease['changes']}
        self.assertIn('FrameGeneration', owned)
        self.assertNotIn('NeuralRendering', owned); self.assertNotIn('ManagedSrEnabled', owned)
        self.assertEqual(settings.restore_dlss_config(after, lease), (raw, ()))

    def test_later_user_enabling_new_defaults_survives_uninstall(self):
        after, lease = settings.prepare_dlss_config(b'', profile='aio2')
        edited = after
        for key in ('NeuralRendering', 'FrameGeneration', 'ManagedSrEnabled'):
            edited = edited.replace((key + '=0').encode(), (key + '=1').encode())
        restored, conflicts = settings.restore_dlss_config(edited, lease)
        for key in ('NeuralRendering', 'FrameGeneration', 'ManagedSrEnabled'):
            self.assertIn((key + '=1').encode(), restored)
            self.assertIn('Standalone.DLSSNR.' + key, conflicts)
        self.assertNotIn(b'WindowedInputScaling=', restored)

    def test_genuine_old_v2_journal_and_legacy_profiles_keep_original_defaults(self):
        fixture = json.loads((Path(__file__).parent / 'fixtures/dlss-aio-v2-lease.json').read_text())
        raw, after = bytes.fromhex(fixture['raw_hex']), bytes.fromhex(fixture['after_hex'])
        self.assertEqual(fixture['journal']['schema'], settings.AIO_V2_SCHEMA)
        self.assertIn(b'NeuralRendering=1', after); self.assertIn(b'FrameGeneration=1', after)
        self.assertNotIn(b'ManagedSrEnabled=', after)
        self.assertEqual(settings.restore_dlss_config(after, fixture['journal']), (raw, ()))
        legacy, lease = settings.prepare_dlss_config(raw, profile='aio')
        self.assertEqual(lease['schema'], settings.AIO_SCHEMA)
        self.assertIn(b'NeuralRendering=1', legacy); self.assertIn(b'FrameGeneration=1', legacy)
        self.assertNotIn(b'ManagedSrEnabled=', legacy)
        self.assertEqual(settings.restore_dlss_config(legacy, lease), (raw, ()))
        feeder, lease = settings.prepare_dlss_config(raw, profile='feeder')
        self.assertEqual(lease['schema'], settings.SCHEMA)
        self.assertIn(b'NeuralUplift=1', feeder)
        self.assertEqual(settings.restore_dlss_config(feeder, lease), (raw, ()))

    def test_new_sr_duplicates_and_wrong_journal_authority_refuse(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            settings.prepare_dlss_config(b'[Standalone.DLSSNR]\nManagedSrEnabled=0\nManagedSrEnabled=1\n', profile='aio2')
        after, lease = settings.prepare_dlss_config(b'', profile='aio2')
        forged = copy.deepcopy(lease)
        row = next(row for row in forged['changes'] if row['key'] == 'ManagedSrEnabled')
        row['after'] = row['after'].replace('=0', '=1')
        forged = settings._seal({k: v for k, v in forged.items() if k != 'record_sha256'})
        with self.assertRaisesRegex(ValueError, 'after-value is not owned'):
            settings.restore_dlss_config(after, forged)
        old_schema = settings._seal(dict({k: v for k, v in lease.items() if k != 'record_sha256'},
            schema=settings.AIO_V2_SCHEMA,
            changes=[row for row in lease['changes'] if row['key'] == 'ManagedSrEnabled']))
        with self.assertRaisesRegex(ValueError, 'Unknown DLSS changed key'):
            settings.restore_dlss_config(after, old_schema)


class PublicGraphicsDefaults(unittest.TestCase):
    def test_fresh_public_defaults_and_conditional_restore(self):
        raw = b'; original\r\n[Foreign]\r\nKeep=1\r\n'
        after, lease = settings.prepare_dlss_config(raw, profile='graphics-world-aio-defaults')
        self.assertTrue(lease['schema'].endswith('-v10'))
        for key in ('FrameGeneration', 'ManagedSrEnabled', 'NeuralRendering',
                    'SmoothInterfaceText', 'SunLighting', 'CharacterShadows',
                    'EmissiveLights', 'EmissiveParticles', 'EmissiveObjects', 'PointLightShadows',
                    'SceneAA', 'AmbientOcclusion', 'AnisotropicFiltering', 'SmoothEmissiveLighting'):
            self.assertIn((key + '=0\r\n').encode(), after)
        self.assertIn(b'SurfaceSaturation=0.0\r\n', after)
        self.assertNotIn(b'ReflexLowLatency', after)
        self.assertIn(b'ShadowedLights=64\r\n', after)
        self.assertIn(b'ParticleShadowLimit=16\r\n', after)
        self.assertIn(b'EmissiveLightLimit=64\r\n', after)
        self.assertIn(b'ParticleLightLimit=16\r\n', after)
        self.assertIn(b'ParticleLightStrengthV3=6.0\r\n', after)
        self.assertIn(b'ParticleLightStrengthUnits=3\r\n', after)
        self.assertNotIn(b'ParticleLightStrengthV2=', after)
        self.assertIn(b'ParticleLightRadiusV2=3.2\r\n', after)
        self.assertIn(b'ParticleLightRadiusUnits=2\r\n', after)
        self.assertNotIn(b'ParticleLightRadius=', after)
        self.assertEqual(settings.restore_dlss_config(after, lease), (raw, ()))
        edited = after.replace(b'PointLightShadows=0', b'PointLightShadows=1')
        restored, conflicts = settings.restore_dlss_config(edited, lease)
        self.assertIn(b'PointLightShadows=1', restored)
        self.assertIn('EQ2Graphics.PointLightShadows', conflicts)

    def test_v9_strength_lease_and_edits_survive_new_default(self):
        fixture = json.loads((Path(__file__).parent / 'fixtures/graphics-defaults-v9-lease.json').read_text())
        raw, lease = fixture['before'].encode(), fixture['journal']
        self.assertTrue(lease['schema'].endswith('-v9'))
        installed = raw + b'ParticleLightStrengthV3=1.0\r\n'
        self.assertEqual(settings.restore_dlss_config(installed, lease), (raw, ()))
        custom = installed.replace(b'ParticleLightStrengthV3=1.0', b'ParticleLightStrengthV3=3.25')
        restored, conflicts = settings.restore_dlss_config(custom, lease)
        self.assertEqual(restored, custom)
        self.assertIn('EQ2Graphics.ParticleLightStrengthV3', conflicts)
        for saved in (installed, custom):
            updated, receipt = settings.prepare_dlss_config(saved, profile='graphics-world-defaults')
            self.assertEqual(updated, saved)
            self.assertEqual(receipt['changes'], [])
        expected = {**settings.V9_GRAPHICS_WORLD_DEFAULTS, ('EQ2Graphics', 'ParticleLightStrengthV3'): '6.0'}
        self.assertEqual(settings.GRAPHICS_WORLD_DEFAULTS, expected)

    def test_legacy_low_migrates_all_three_switches_and_can_be_restored_exactly(self):
        import texturequest_quality as quality
        fixture = json.loads((Path(__file__).parent / 'fixtures/graphics-defaults-v8-lease.json').read_text())
        raw, old = bytes.fromhex(fixture['raw_hex']), bytes.fromhex(fixture['after_hex'])
        self.assertEqual(settings.restore_dlss_config(old, fixture['journal']), (raw, ()))
        old = old.replace(b'PointLightShadows=1', b'pointlightshadows = 1 ; preserve')
        self.assertEqual(quality.detect(old), 'Low')
        after, lease = settings.prepare_dlss_config(old, profile='graphics-world-aio-defaults')
        self.assertIn(b'pointlightshadows = 0 ; preserve', after)
        self.assertIn(b'AnisotropicFiltering=0', after)
        self.assertIn(b'AmbientOcclusion=0', after)
        self.assertIn(b'SceneAA=0', after)
        self.assertEqual(quality.detect(after), 'Low')
        self.assertEqual(settings.restore_dlss_config(after, lease), (old, ()))
        repeated, again = settings.prepare_dlss_config(after, profile='graphics-world-aio-defaults')
        self.assertEqual(repeated, after)
        self.assertEqual(again['changes'], [])
        # A partial or forged migration must never be usable as authority to
        # restore an arbitrary previous value on uninstall.
        for change_kind in ('partial', 'forged'):
            changed = copy.deepcopy(lease['changes'])
            if change_kind == 'partial':
                changed = [row for row in changed if row['key'] != 'AmbientOcclusion']
            else:
                item = next(row for row in changed if row['key'] == 'AmbientOcclusion')
                item['before'] = 'AmbientOcclusion=7\r\n'
            fake = settings._seal(dict({k:v for k,v in lease.items() if k != 'record_sha256'}, changes=changed))
            with self.assertRaises(ValueError):
                settings.restore_dlss_config(after, fake)

    def test_legacy_custom_controls_are_never_migrated_as_stock_low(self):
        fixture = json.loads((Path(__file__).parent / 'fixtures/graphics-defaults-v8-lease.json').read_text())
        old = bytes.fromhex(fixture['after_hex'])
        for before, custom in ((b'CharacterShadows=0', b'CharacterShadows=1'),
                               (b'SmoothInterfaceText=0', b'SmoothInterfaceText=1'),
                               (b'SurfaceSaturation=0.0', b'SurfaceSaturation=15.25'),
                               (b'ParticleLightLimit=16', b'ParticleLightLimit=35'),
                               (b'Anisotropy=16', b'Anisotropy=16\r\nSceneAA=0')):
            modified = old.replace(before, custom)
            self.assertNotEqual(modified, old)
            refreshed, lease = settings.prepare_dlss_config(modified, profile='graphics-world-aio-defaults')
            self.assertEqual(refreshed, modified)
            self.assertEqual(lease['changes'], [])

    def test_saved_choices_are_not_reset_by_new_defaults(self):
        raw = (b'[EQ2Graphics]\r\nPointLightShadows=1\r\nEmissiveLights=1\r\n'
               b'AmbientOcclusion=0\r\nSunLighting=1\r\nSunSoftness=2.5\r\n'
               b'SmoothInterfaceText=1\r\nShadowedLights=27\r\nParticleLightLimit=37\r\n'
               b'[Standalone.DLSSNR]\r\nFrameGeneration=1\r\nNeuralRendering=1\r\n'
               b'[TextureQuest]\r\nReflexLowLatency=1\r\n')
        after, lease = settings.prepare_dlss_config(raw, profile='graphics-world-aio-defaults')
        for line in raw.splitlines(keepends=True):
            self.assertIn(line, after)
        self.assertEqual(settings.restore_dlss_config(after, lease), (raw, ()))
        repeated, journal = settings.prepare_dlss_config(after, profile='graphics-world-aio-defaults')
        self.assertEqual(repeated, after)
        self.assertEqual(journal['changes'], [])

    def test_genuine_v1_defaults_lease_still_restores_exactly(self):
        fixture = json.loads((Path(__file__).parent / 'fixtures/graphics-defaults-v1-lease.json').read_text())
        raw, after = bytes.fromhex(fixture['raw_hex']), bytes.fromhex(fixture['after_hex'])
        self.assertTrue(fixture['journal']['schema'].endswith('-v1'))
        self.assertIn(b'ReflexLowLatency=1', after)
        self.assertIn(b'SunLighting=1', after)
        self.assertEqual(settings.restore_dlss_config(after, fixture['journal']), (raw, ()))

    def test_particle_defaults_defer_to_saved_older_units_and_preserve_partial_current_saves(self):
        for saved, has_current in (
            ('ParticleLightStrength=0\n', False),
            ('ParticleLightStrength=2.5\n', False),
            ('ParticleLightStrengthV2=0.5\nParticleLightStrengthUnits=2\n', False),
            ('particlelightstrengthv2=0\n', False),
            ('ParticleLightStrengthV2=0.5\nParticleLightStrength=25\n', False),
            ('ParticleLightStrengthV3=0\n', True),
            ('ParticleLightStrengthV3=1\nParticleLightStrengthV2=8\nParticleLightStrengthUnits=2\n', True),
        ):
            with self.subTest(saved=saved):
                raw = ('[eq2graphics]\n' + saved).encode()
                after, lease = settings.prepare_dlss_config(raw, profile='graphics-world-defaults')
                for line in raw.splitlines(keepends=True):
                    self.assertIn(line, after)
                if not has_current:
                    self.assertNotIn(b'ParticleLightStrengthV3=', after)
                    if 'ParticleLightStrengthUnits=' not in saved:
                        self.assertNotIn(b'ParticleLightStrengthUnits=', after)
                elif 'ParticleLightStrengthUnits=' not in saved:
                    self.assertIn(b'ParticleLightStrengthUnits=3\n', after)
                self.assertEqual(settings.prepare_dlss_config(after, profile='graphics-world-defaults')[0], after)
                self.assertEqual(settings.restore_dlss_config(after, lease), (raw, ()))

    def test_genuine_v4_defaults_lease_retains_its_original_strength_authority(self):
        fixture = json.loads((Path(__file__).parent / 'fixtures/graphics-defaults-v4-lease.json').read_text())
        raw, after = bytes.fromhex(fixture['raw_hex']), bytes.fromhex(fixture['after_hex'])
        self.assertTrue(fixture['journal']['schema'].endswith('-v4'))
        self.assertIn(b'ParticleLightStrengthV2=1.0', after)
        self.assertIn(b'ParticleLightStrengthUnits=2', after)
        self.assertEqual(settings.restore_dlss_config(after, fixture['journal']), (raw, ()))
        edited = after.replace(b'ParticleLightStrengthV2=1.0', b'ParticleLightStrengthV2=0.5')
        restored, conflicts = settings.restore_dlss_config(edited, fixture['journal'])
        self.assertIn(b'ParticleLightStrengthV2=0.5', restored)
        self.assertIn('EQ2Graphics.ParticleLightStrengthV2', conflicts)

    def test_radius_defaults_defer_to_legacy_and_keep_partial_current_saves(self):
        for saved, has_current in (
            ('ParticleLightRadius=5.03\n', False),
            ('particlelightradius=1\n', False),
            ('ParticleLightRadius=16\nParticleLightRadiusUnits=2\n', False),
            ('ParticleLightRadius=invalid\n', False),
            ('ParticleLightRadiusV2=1\n', True),
            ('ParticleLightRadiusV2=3.2\n', True),
            ('ParticleLightRadiusV2=0.2\nParticleLightRadius=5.03\n', True),
            ('ParticleLightRadiusV2=invalid\nParticleLightRadiusUnits=1\n', True),
        ):
            with self.subTest(saved=saved):
                raw = ('[eq2graphics]\n' + saved).encode()
                after, lease = settings.prepare_dlss_config(raw, profile='graphics-world-defaults')
                for line in raw.splitlines(keepends=True):
                    self.assertIn(line, after)
                if not has_current:
                    self.assertNotIn(b'ParticleLightRadiusV2=', after)
                    if 'ParticleLightRadiusUnits=' not in saved:
                        self.assertNotIn(b'ParticleLightRadiusUnits=', after)
                elif 'ParticleLightRadiusUnits=' not in saved:
                    self.assertIn(b'ParticleLightRadiusUnits=2\n', after)
                self.assertEqual(settings.prepare_dlss_config(after, profile='graphics-world-defaults')[0], after)
                self.assertEqual(settings.restore_dlss_config(after, lease), (raw, ()))

    def test_genuine_v5_defaults_lease_retains_original_radius_authority(self):
        fixture = json.loads((Path(__file__).parent / 'fixtures/graphics-defaults-v5-lease.json').read_text())
        raw, after = bytes.fromhex(fixture['raw_hex']), bytes.fromhex(fixture['after_hex'])
        self.assertTrue(fixture['journal']['schema'].endswith('-v5'))
        self.assertIn(b'ParticleLightRadius=1.0', after)
        self.assertNotIn(b'ParticleLightRadiusV2=', after)
        self.assertEqual(settings.restore_dlss_config(after, fixture['journal']), (raw, ()))
        edited = after.replace(b'ParticleLightRadius=1.0', b'ParticleLightRadius=5.03')
        restored, conflicts = settings.restore_dlss_config(edited, fixture['journal'])
        self.assertIn(b'ParticleLightRadius=5.03', restored)
        self.assertIn('EQ2Graphics.ParticleLightRadius', conflicts)


    def test_genuine_v6_defaults_lease_retains_old_low_feature_authority(self):
        fixture = json.loads((Path(__file__).parent / 'fixtures/graphics-defaults-v6-lease.json').read_text())
        raw, after = bytes.fromhex(fixture['raw_hex']), bytes.fromhex(fixture['after_hex'])
        self.assertTrue(fixture['journal']['schema'].endswith('-v6'))
        self.assertIn(b'CharacterShadows=1', after)
        self.assertIn(b'EmissiveParticles=1', after)
        self.assertIn(b'ParticleLightRadiusV2=1.0', after)
        self.assertEqual(settings.restore_dlss_config(after, fixture['journal']), (raw, ()))
        # New defaults must not silently reapply a tier during app refresh.
        refreshed, new_lease = settings.prepare_dlss_config(after, profile='graphics-world-defaults')
        self.assertEqual(refreshed, after)
        self.assertEqual(new_lease['changes'], [])
        edited = after.replace(b'CharacterShadows=1', b'CharacterShadows=0')
        restored, conflicts = settings.restore_dlss_config(edited, fixture['journal'])
        self.assertIn(b'CharacterShadows=0', restored)
        self.assertIn('EQ2Graphics.CharacterShadows', conflicts)


if __name__ == '__main__':
    unittest.main()
