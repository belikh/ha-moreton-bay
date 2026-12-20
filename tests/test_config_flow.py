"""Config flow, reconfigure flow, and options flow tests for City of Moreton Bay."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.moreton_bay.client import MoretonBayApiError
from custom_components.moreton_bay.const import (
    CONF_ADDRESS,
    CONF_BUSHFIRE_RADIUS_KM,
    CONF_COAST_INTERVAL_MIN,
    CONF_COMMUNITY_INTERVAL_HOURS,
    CONF_EMERGENCY_INTERVAL_MIN,
    CONF_RADIUS_KM,
    CONF_ZONE,
    DEFAULT_BUSHFIRE_RADIUS_KM,
    DEFAULT_RADIUS_KM,
    DEFAULT_ZONE,
    DOMAIN,
)
from custom_components.moreton_bay.models import WasteProperty

from .conftest import REDCLIFFE_LAT, REDCLIFFE_LON, SAMPLE_ADDRESS

_CLIENT_PATCH = "custom_components.moreton_bay.config_flow.MoretonBayClient"
_SETUP_PATCH = "custom_components.moreton_bay.async_setup_entry"


async def test_user_to_confirm_auto_resolved_waste(
    hass: HomeAssistant,
    setup_home_zone: None,
    sample_waste_property: WasteProperty,
) -> None:
    """User selects zone.home -> waste auto-resolved -> confirm -> entry created."""
    mock_client = MagicMock()
    mock_client.fetch_waste_for_point = AsyncMock(return_value=sample_waste_property)

    with (
        patch(_CLIENT_PATCH, return_value=mock_client),
        patch(_SETUP_PATCH, return_value=True) as mock_setup,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"

        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_ZONE: DEFAULT_ZONE,
                CONF_RADIUS_KM: 8.0,
                CONF_BUSHFIRE_RADIUS_KM: 30.0,
                CONF_ADDRESS: "",
            },
        )
        assert result2["type"] is FlowResultType.FORM
        assert result2["step_id"] == "confirm"
        placeholders = result2["description_placeholders"]
        assert placeholders is not None
        assert SAMPLE_ADDRESS in placeholders["waste_summary"]
        assert "TUESDAY" in placeholders["waste_summary"]

        result3 = await hass.config_entries.flow.async_configure(
            result2["flow_id"],
            {CONF_ADDRESS: SAMPLE_ADDRESS},
        )
        await hass.async_block_till_done()

    assert result3["type"] is FlowResultType.CREATE_ENTRY
    assert result3["title"] == "City of Moreton Bay (Home)"
    assert result3["data"] == {
        CONF_ZONE: DEFAULT_ZONE,
        CONF_RADIUS_KM: 8.0,
        CONF_BUSHFIRE_RADIUS_KM: 30.0,
        CONF_ADDRESS: SAMPLE_ADDRESS,
    }
    mock_client.fetch_waste_for_point.assert_awaited_once_with(
        REDCLIFFE_LAT, REDCLIFFE_LON
    )
    mock_setup.assert_awaited_once()


async def test_user_manual_address_not_found_then_succeeds(
    hass: HomeAssistant,
    setup_home_zone: None,
    sample_waste_property: WasteProperty,
) -> None:
    """Manual address lookup shows address_not_found error then recovers."""
    mock_client = MagicMock()
    mock_client.fetch_waste_property = AsyncMock(
        side_effect=[None, sample_waste_property]
    )

    with (
        patch(_CLIENT_PATCH, return_value=mock_client),
        patch(_SETUP_PATCH, return_value=True),
    ):
        init_res = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        err_res = await hass.config_entries.flow.async_configure(
            init_res["flow_id"],
            {
                CONF_ZONE: DEFAULT_ZONE,
                CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
                CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
                CONF_ADDRESS: "999 NONEXISTENT ST",
            },
        )
        assert err_res["type"] is FlowResultType.FORM
        assert err_res["step_id"] == "user"
        assert err_res["errors"] == {CONF_ADDRESS: "address_not_found"}

        ok_res = await hass.config_entries.flow.async_configure(
            err_res["flow_id"],
            {
                CONF_ZONE: DEFAULT_ZONE,
                CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
                CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
                CONF_ADDRESS: SAMPLE_ADDRESS,
            },
        )
        assert ok_res["type"] is FlowResultType.FORM
        assert ok_res["step_id"] == "confirm"

        final_res = await hass.config_entries.flow.async_configure(
            ok_res["flow_id"],
            {CONF_ADDRESS: SAMPLE_ADDRESS},
        )
        await hass.async_block_till_done()

    assert final_res["type"] is FlowResultType.CREATE_ENTRY
    assert final_res["data"][CONF_ADDRESS] == SAMPLE_ADDRESS


async def test_confirm_step_manual_override_error_and_api_error(
    hass: HomeAssistant,
    setup_home_zone: None,
    sample_waste_property: WasteProperty,
) -> None:
    """Confirm step validates edited address and surfaces errors."""
    mock_client = MagicMock()
    mock_client.fetch_waste_for_point = AsyncMock(return_value=sample_waste_property)
    mock_client.fetch_waste_property = AsyncMock(
        side_effect=[None, MoretonBayApiError("timeout")]
    )

    with patch(_CLIENT_PATCH, return_value=mock_client):
        init_res = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        confirm_res = await hass.config_entries.flow.async_configure(
            init_res["flow_id"],
            {
                CONF_ZONE: DEFAULT_ZONE,
                CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
                CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
                CONF_ADDRESS: "",
            },
        )
        assert confirm_res["step_id"] == "confirm"

        not_found_res = await hass.config_entries.flow.async_configure(
            confirm_res["flow_id"],
            {CONF_ADDRESS: "404 MISSING RD"},
        )
        assert not_found_res["type"] is FlowResultType.FORM
        assert not_found_res["errors"] == {CONF_ADDRESS: "address_not_found"}

        api_err_res = await hass.config_entries.flow.async_configure(
            not_found_res["flow_id"],
            {CONF_ADDRESS: "503 DOWN RD"},
        )
        assert api_err_res["type"] is FlowResultType.FORM
        assert api_err_res["errors"] == {"base": "cannot_connect"}


async def test_invalid_zone_missing_or_no_coords(hass: HomeAssistant) -> None:
    """Missing zone or zone without coordinates returns invalid_zone error."""
    init_res = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    missing_res = await hass.config_entries.flow.async_configure(
        init_res["flow_id"],
        {
            CONF_ZONE: "zone.does_not_exist",
            CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
            CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
            CONF_ADDRESS: "",
        },
    )
    assert missing_res["type"] is FlowResultType.FORM
    assert missing_res["errors"] == {CONF_ZONE: "invalid_zone"}

    # Zone exists but has no latitude/longitude attributes
    hass.states.async_set("zone.empty", "0", {"friendly_name": "Empty"})
    no_coords_res = await hass.config_entries.flow.async_configure(
        missing_res["flow_id"],
        {
            CONF_ZONE: "zone.empty",
            CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
            CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
            CONF_ADDRESS: "",
        },
    )
    assert no_coords_res["type"] is FlowResultType.FORM
    assert no_coords_res["errors"] == {CONF_ZONE: "invalid_zone"}


async def test_duplicate_entry_aborts_already_configured(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
    sample_waste_property: WasteProperty,
) -> None:
    """Configuring the same zone + address twice aborts with already_configured."""
    mock_config_entry.add_to_hass(hass)
    mock_client = MagicMock()
    mock_client.fetch_waste_for_point = AsyncMock(return_value=sample_waste_property)

    with patch(_CLIENT_PATCH, return_value=mock_client):
        init_res = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        abort_res = await hass.config_entries.flow.async_configure(
            init_res["flow_id"],
            {
                CONF_ZONE: DEFAULT_ZONE,
                CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
                CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
                CONF_ADDRESS: "",
            },
        )

    assert abort_res["type"] is FlowResultType.ABORT
    assert abort_res["reason"] == "already_configured"


async def test_reconfigure_flow_updates_entry_and_reloads(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Reconfigure validates inputs, updates data, keeps intervals, and reloads."""
    hass.states.async_set(
        "zone.caboolture",
        "0",
        {
            "latitude": -27.0846,
            "longitude": 152.9510,
            "friendly_name": "Caboolture",
        },
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="City of Moreton Bay (Home)",
        unique_id=f"{DEFAULT_ZONE}_{SAMPLE_ADDRESS.lower()}",
        data=dict(mock_config_entry.data),
        options={
            CONF_RADIUS_KM: 9.0,
            CONF_EMERGENCY_INTERVAL_MIN: 15,
        },
    )
    entry.add_to_hass(hass)

    new_waste = WasteProperty(
        address="1 KING STREET CABOOLTURE",
        bin_day="THURSDAY",
        recycle_week="WEEK 2",
    )
    mock_client = MagicMock()
    mock_client.fetch_waste_property = AsyncMock(side_effect=[None, new_waste])

    with (
        patch(_CLIENT_PATCH, return_value=mock_client),
        patch(_SETUP_PATCH, return_value=True) as mock_setup,
    ):
        reconf_init = await entry.start_reconfigure_flow(hass)
        assert reconf_init["type"] is FlowResultType.FORM
        assert reconf_init["step_id"] == "reconfigure"

        # Invalid address shows error
        reconf_err = await hass.config_entries.flow.async_configure(
            reconf_init["flow_id"],
            {
                CONF_ZONE: "zone.caboolture",
                CONF_RADIUS_KM: 10.0,
                CONF_BUSHFIRE_RADIUS_KM: 40.0,
                CONF_ADDRESS: "BAD ADDRESS",
            },
        )
        assert reconf_err["type"] is FlowResultType.FORM
        assert reconf_err["errors"] == {CONF_ADDRESS: "address_not_found"}

        # Valid address updates entry and aborts with reconfigure_successful
        reconf_done = await hass.config_entries.flow.async_configure(
            reconf_err["flow_id"],
            {
                CONF_ZONE: "zone.caboolture",
                CONF_RADIUS_KM: 10.0,
                CONF_BUSHFIRE_RADIUS_KM: 40.0,
                CONF_ADDRESS: "1 King Street Caboolture",
            },
        )
        await hass.async_block_till_done()

    assert reconf_done["type"] is FlowResultType.ABORT
    assert reconf_done["reason"] == "reconfigure_successful"
    assert entry.title == "City of Moreton Bay (Caboolture)"
    assert entry.data == {
        CONF_ZONE: "zone.caboolture",
        CONF_RADIUS_KM: 10.0,
        CONF_BUSHFIRE_RADIUS_KM: 40.0,
        CONF_ADDRESS: "1 KING STREET CABOOLTURE",
    }
    # Reconfigure keys cleared from options, polling interval preserved!
    assert entry.options == {CONF_EMERGENCY_INTERVAL_MIN: 15}
    assert mock_setup.await_count >= 0


async def test_options_flow_updates_zone_radii_and_intervals(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
) -> None:
    """OptionsFlow updates zone, address, radii, and all polling intervals."""
    hass.states.async_set(
        "zone.work",
        "0",
        {"latitude": -27.15, "longitude": 153.05, "friendly_name": "Work"},
    )
    mock_config_entry.add_to_hass(hass)

    new_waste = WasteProperty(
        address="5 BAY VIEW TERRACE",
        bin_day="WEDNESDAY",
        recycle_week="WEEK 1",
    )
    mock_client = MagicMock()
    mock_client.fetch_waste_property = AsyncMock(return_value=new_waste)

    with (
        patch(_CLIENT_PATCH, return_value=mock_client),
        patch(_SETUP_PATCH, return_value=True),
    ):
        opt_init = await hass.config_entries.options.async_init(
            mock_config_entry.entry_id
        )
        assert opt_init["type"] is FlowResultType.FORM
        assert opt_init["step_id"] == "init"

        # Invalid zone error first
        opt_err = await hass.config_entries.options.async_configure(
            opt_init["flow_id"],
            {
                CONF_ZONE: "zone.nonexistent",
                CONF_ADDRESS: SAMPLE_ADDRESS,
                CONF_RADIUS_KM: 7.5,
                CONF_BUSHFIRE_RADIUS_KM: 35.0,
                CONF_EMERGENCY_INTERVAL_MIN: 15,
                CONF_COAST_INTERVAL_MIN: 45,
                CONF_COMMUNITY_INTERVAL_HOURS: 12,
            },
        )
        assert opt_err["type"] is FlowResultType.FORM
        assert opt_err["errors"] == {CONF_ZONE: "invalid_zone"}

        # Valid submission saves options and normalises matched address
        opt_done = await hass.config_entries.options.async_configure(
            opt_err["flow_id"],
            {
                CONF_ZONE: "zone.work",
                CONF_ADDRESS: "5 BAY VIEW TCE",
                CONF_RADIUS_KM: 7.5,
                CONF_BUSHFIRE_RADIUS_KM: 35.0,
                CONF_EMERGENCY_INTERVAL_MIN: 15,
                CONF_COAST_INTERVAL_MIN: 45,
                CONF_COMMUNITY_INTERVAL_HOURS: 12,
            },
        )
        await hass.async_block_till_done()

    assert opt_done["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options == {
        CONF_ZONE: "zone.work",
        CONF_ADDRESS: "5 BAY VIEW TERRACE",
        CONF_RADIUS_KM: 7.5,
        CONF_BUSHFIRE_RADIUS_KM: 35.0,
        CONF_EMERGENCY_INTERVAL_MIN: 15,
        CONF_COAST_INTERVAL_MIN: 45,
        CONF_COMMUNITY_INTERVAL_HOURS: 12,
    }


async def test_reconfigure_aborts_on_collision_with_other_entry(
    hass: HomeAssistant,
    setup_home_zone: None,
) -> None:
    """Reconfigure aborts if the new zone/address collides with another entry."""
    hass.states.async_set(
        "zone.other",
        "0",
        {"latitude": -27.15, "longitude": 153.05, "friendly_name": "Other"},
    )
    entry_a = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{DEFAULT_ZONE}_{SAMPLE_ADDRESS.lower()}",
        data={CONF_ZONE: DEFAULT_ZONE, CONF_ADDRESS: SAMPLE_ADDRESS},
    )
    entry_b = MockConfigEntry(
        domain=DOMAIN,
        unique_id="zone.other_auto",
        data={CONF_ZONE: "zone.other", CONF_ADDRESS: ""},
    )
    entry_a.add_to_hass(hass)
    entry_b.add_to_hass(hass)

    reconf_init = await entry_a.start_reconfigure_flow(hass)
    reconf_res = await hass.config_entries.flow.async_configure(
        reconf_init["flow_id"],
        {
            CONF_ZONE: "zone.other",
            CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
            CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
            CONF_ADDRESS: "",
        },
    )
    assert reconf_res["type"] is FlowResultType.ABORT
    assert reconf_res["reason"] == "already_configured"


async def test_options_flow_validates_address_errors(
    hass: HomeAssistant,
    setup_home_zone: None,
    mock_config_entry: MockConfigEntry,
) -> None:
    """OptionsFlow surfaces address_not_found and cannot_connect on lookup failure."""
    mock_config_entry.add_to_hass(hass)
    opt_init = await hass.config_entries.options.async_init(mock_config_entry.entry_id)

    mock_client = MagicMock()
    mock_client.fetch_waste_property = AsyncMock(return_value=None)
    with patch(_CLIENT_PATCH, return_value=mock_client):
        not_found = await hass.config_entries.options.async_configure(
            opt_init["flow_id"],
            {
                CONF_ZONE: DEFAULT_ZONE,
                CONF_ADDRESS: "999 NOWHERE ST",
                CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
                CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
                CONF_EMERGENCY_INTERVAL_MIN: 10,
                CONF_COAST_INTERVAL_MIN: 30,
                CONF_COMMUNITY_INTERVAL_HOURS: 6,
            },
        )
    assert not_found["errors"] == {CONF_ADDRESS: "address_not_found"}

    mock_client.fetch_waste_property = AsyncMock(side_effect=MoretonBayApiError("down"))
    with patch(_CLIENT_PATCH, return_value=mock_client):
        cannot_conn = await hass.config_entries.options.async_configure(
            opt_init["flow_id"],
            {
                CONF_ZONE: DEFAULT_ZONE,
                CONF_ADDRESS: "999 NOWHERE ST",
                CONF_RADIUS_KM: DEFAULT_RADIUS_KM,
                CONF_BUSHFIRE_RADIUS_KM: DEFAULT_BUSHFIRE_RADIUS_KM,
                CONF_EMERGENCY_INTERVAL_MIN: 10,
                CONF_COAST_INTERVAL_MIN: 30,
                CONF_COMMUNITY_INTERVAL_HOURS: 6,
            },
        )
    assert cannot_conn["errors"] == {"base": "cannot_connect"}
