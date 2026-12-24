"""Fail-closed validation for USDC-on-Solana withdrawal destinations."""


_BITCOIN_TAPROOT_PREFIXES = ("bc1p", "tb1p", "bcrt1p")
_BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _is_solana_address(address: str) -> bool:
    value = 0
    for character in address:
        digit = _BASE58_ALPHABET.find(character)
        if digit < 0:
            return False
        value = value * 58 + digit

    decoded_length = (value.bit_length() + 7) // 8
    leading_zeroes = len(address) - len(address.lstrip("1"))
    return decoded_length + leading_zeroes == 32


def validate_usdc_sol_withdrawal_destination(
    asset: str,
    destination_address: str,
    *,
    network_fee_asset: str | None = None,
) -> None:
    """Reject USDC.SOL withdrawals unless the destination is a Solana address.

    This is a pure preflight check: it does not submit a withdrawal or modify a
    ledger. Opaque external-account IDs are rejected; callers must resolve them
    to their verified destination address before invoking this guard.
    """
    if not isinstance(asset, str) or asset.strip().upper() != "USDC.SOL":
        raise ValueError("This guard only accepts the USDC.SOL asset.")
    if not isinstance(destination_address, str) or not destination_address.strip():
        raise ValueError("A destination address is required.")

    destination = destination_address.strip()
    if destination.lower().startswith(_BITCOIN_TAPROOT_PREFIXES):
        raise ValueError("USDC.SOL cannot be withdrawn to a Bitcoin Taproot address.")

    if not _is_solana_address(destination):
        raise ValueError("Destination is not a valid Solana address.")

    if network_fee_asset is not None:
        if not isinstance(network_fee_asset, str) or network_fee_asset.strip().upper() != "SOL":
            raise ValueError("USDC.SOL withdrawal network fees must be denominated in SOL.")
