"""SQLAlchemy models for manufacturer data."""
from typing import Optional

from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    Index,
)
from sqlalchemy.orm import relationship, DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ItemMasterManufacturer(Base):
    """Item master manufacturer reference table."""
    __tablename__ = "mdm_item_master_manufacturer_reference"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hers_number: Mapped[Optional[str]] = mapped_column(String(50), index=True, nullable=True)
    manufacturer_part_number: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    oem_part_number: Mapped[Optional[str]] = mapped_column(String(100), index=True, nullable=True)
    oem_model_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    oem_serial_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    drawing_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    tag_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    assembly_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    material_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    material_number: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    manufacturer_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("mdm_manufacturer_details.id"), nullable=True
    )

    manufacturer: Mapped[Optional["ManufacturerDetails"]] = relationship(
        "ManufacturerDetails", foreign_keys=[manufacturer_id]
    )

    __table_args__ = (
        Index("idx_item_master_search", "hers_number", "manufacturer_part_number", "oem_part_number"),
    )


class ManufacturerDetails(Base):
    """Manufacturer details table."""
    __tablename__ = "mdm_manufacturer_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    manufacturer_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    manufacturer_name: Mapped[str] = mapped_column(String(255), nullable=False)

    items: Mapped[list["ItemMasterManufacturer"]] = relationship(
        "ItemMasterManufacturer", back_populates="manufacturer"
    )
