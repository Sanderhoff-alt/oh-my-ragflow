//go:build ee

package dao

import (
	"context"

	mpdao "ragflow/extensions/model-platform/backend/dao"
	mpentity "ragflow/extensions/model-platform/backend/entity"
	mpmigration "ragflow/extensions/model-platform/backend/migration"
	mpworker "ragflow/extensions/model-platform/backend/worker"
	"ragflow/internal/entity"

	"gorm.io/gorm"
)

func init() {
	mpworker.SetDBProvider(GetDB)
}

// tenantDAOTestExtraModels registers platform_tenant_reconcile in test migrations.
func tenantDAOTestExtraModels() []interface{} {
	return []interface{}{
		&mpentity.TenantReconcileRecord{},
		&mpentity.UserDefaultPreference{},
		&mpentity.GatewaySpendLog{},
		&mpentity.TenantUsageDaily{},
		&mpentity.PlatformManagedModel{},
		&mpentity.ModelPublishTask{},
		&mpentity.ModelPublishItem{},
	}
}

// migrateBillingSchemaEE applies model platform schema migrations.
func migrateBillingSchemaEE(ctx context.Context, db *gorm.DB) error {
	if err := mpmigration.MigrateReconcileSchema(ctx, db); err != nil {
		return err
	}
	if err := mpmigration.MigratePreferenceSchema(ctx, db); err != nil {
		return err
	}
	if err := mpmigration.MigrateSpendLogSchema(ctx, db); err != nil {
		return err
	}
	if err := mpmigration.MigrateUsageSchema(ctx, db); err != nil {
		return err
	}
	if err := mpmigration.MigratePublishSchema(ctx, db); err != nil {
		return err
	}
	return mpmigration.BackfillManagedCatalog(ctx, db)
}

// initializeTenantDefaultRoleEE initializes platform reconcile record inside the transaction.
func initializeTenantDefaultRoleEE(ctx context.Context, db *gorm.DB, tenant *entity.Tenant) error {
	if tenant == nil || tenant.ID == "" {
		return nil
	}
	return mpdao.OnTenantCreateHook(ctx, db, tenant.ID)
}
